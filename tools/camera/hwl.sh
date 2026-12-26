#!/bin/bash
# CP2A private inputs only. Do not start vendor services.
set -euo pipefail
serial=${1:?panther USB serial}
d=${2:?private archive directory}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
extra=()
mode=
if [[ $# -gt 2 && ( $3 == --lwis || $3 == --binderfs || $3 == --mali ) ]]; then
    inc=${LWIS_INCLUDE:-out/p1-camera}
    LC_ALL=C shasum -a256 "$inc/lwis_commands.h" | grep '^bea220cdbfbf5aa62220b35378ef0c2b5f1ce34ad06334f100e7bdd255aa6fe3 '
    extra=(-DWITH_LWIS -I"$inc" tools/camera/hwl_lwis.c)
    mode=$3
fi
if [[ ${HWL_METADATA:-0} == 1 ]]; then extra+=(-DHWL_METADATA); fi
if [[ ${HWL_SESSION:-0} == 1 ]]; then
    [[ ${HWL_METADATA:-0} == 1 && $mode == --mali ]]
    extra+=(-DHWL_SESSION)
fi
if [[ ${HWL_MAPPER:-0} == 1 ]]; then
    [[ ${HWL_SESSION:-0} == 1 ]]
    extra+=(-DHWL_MAPPER)
fi
if [[ ${HWL_BRIDGE:-0} == 1 ]]; then
    [[ ${HWL_MAPPER:-0} == 1 && ${HWL_JANEIRO:-0} == 1 && ${HWL_GXP:-0} == 1 && ${HWL_FRAME:-0} == 0 ]]
    extra+=(-DHWL_BRIDGE)
fi
if [[ ${HWL_CONFIGURE:-0} == 1 ]]; then
    [[ ${HWL_MAPPER:-0} == 1 ]]
    extra+=(-DHWL_CONFIGURE)
fi
if [[ ${HWL_FRAME:-0} == 1 ]]; then
    [[ ${HWL_CONFIGURE:-0} == 1 ]]
    extra+=(-DHWL_FRAME)
fi
frames=${HWL_PREVIEW:-0}
[[ $frames == 0 || $frames == 1 ]]
if [[ ${HWL_BURST:-0} == 1 ]]; then
    [[ $frames == 1 ]]
    frames=8
fi
driver=${HWL_CP2A_DRIVER:-0}
[[ $driver == 0 || $driver == 1 ]]
if [[ $driver == 1 ]]; then
    [[ $frames == 1 || ( $frames == 8 && ${HWL_REPEAT:-0} == 1 ) ]]
    [[ ${HWL_DRIVER_REPEAT:-0} == 0 && ${HWL_DRIVER_CAPTURE:-0} == 0 && ${HWL_DRIVER_CONFIG:-0} == 0 ]]
    [[ ${HWL_GXP:-0} == 1 && ${HWL_CL_SEGMENTER:-0} == 1 ]]
fi
binder=${HWL_DRIVER_BINDER:-0}
[[ $binder == 0 || ( $binder == 1 && $driver == 1 && $frames == 8 ) ]]
kit=${HWL_KIT_CP2A:-0}
stream=${HWL_KIT_STREAM:-0}
live=${HWL_KIT_LIVE:-0}
[[ $stream == 0 || ( $stream == 1 && $kit == 1 && $live == 0 ) ]]
[[ $live == 0 || ( $live == 1 && $kit == 1 ) ]]
[[ ${HWL_KIT_DISPLAY:-0} == 0 ]]
[[ $kit == 0 || $kit == 1 ]]
if [[ $kit == 1 ]]; then
    [[ $driver == 1 && $binder == 0 && $frames == 8 && ${HWL_KIT_SYNTH:-0} == 0 && ${HWL_ENUM_ONLY:-0} == 0 ]]
    extra+=(-DHWL_KIT_CP2A)
fi
repeat=${HWL_REPEAT:-0}
[[ $repeat == 0 || ( $repeat == 1 && $frames == 8 ) ]]
if [[ ${HWL_PREVIEW:-0} == 1 ]]; then
    [[ ${HWL_BRIDGE:-0} == 1 && ${HWL_CONFIGURE:-0} == 1 && ${HWL_NO_RECTIFACE:-0} == 1 && ${HWL_COMPILER:-0} == 1 ]]
    limit=$frames
    if [[ $stream == 1 ]]; then
        limit=120
        extra+=(-DHWL_KIT_STREAM)
    fi
    extra+=(-DHWL_PREVIEW "-DHWL_PREVIEW_COUNT=$limit" -fno-exceptions)
fi
if [[ ${HWL_COMPILER:-0} == 1 ]]; then
    [[ ${HWL_CONFIGURE:-0} == 1 && ${HWL_JANEIRO:-0} == 1 ]]
    extra+=(-DHWL_COMPILER)
fi
if [[ ${HWL_CL_SEGMENTER:-0} == 1 ]]; then extra+=(-DHWL_CL_SEGMENTER); fi
if [[ ${HWL_SHIP_GRAPH:-0} == 1 ]]; then extra+=(-DHWL_SHIP_GRAPH); fi
if [[ ${HWL_NO_RECTIFACE:-0} == 1 ]]; then extra+=(-DHWL_NO_RECTIFACE); fi
host=${NDK_HOST_TAG:-darwin-x86_64}
"$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror -Wl,--export-dynamic -s tools/camera/hwl.c tools/camera/hwl_trace.c tools/camera/hwl_stack.c tools/camera/hwl_ids.cpp ${extra[@]+"${extra[@]}"} -ldl -llog -o "$d/hwl"
python3 - "$d/runtime.tar" <<'CHECK'
import hashlib, sys, tarfile
from pathlib import Path
expected = {'stage/'+Path(p).name: h for h, src, p in
            map(str.split, Path('tools/peripherals/cp2a.sha256').read_text().splitlines())}
with tarfile.open(sys.argv[1]) as archive:
    seen = set()
    for f in archive:
        if not f.isfile() or f.name in seen:
            raise ValueError(f.name)
        seen.add(f.name)
        if f.name in ('stage/SHA256SUMS', 'stage/load-private', 'stage/gps-table', 'stage/gps-table.sh'):
            continue
        if hashlib.sha256(archive.extractfile(f).read()).hexdigest() != expected.pop(f.name):
            raise ValueError(f.name)
    if expected:
        raise ValueError('incomplete CP2A runtime')
CHECK
files=(hwl runtime.tar)
if [[ ${HWL_BRIDGE:-0} == 1 ]]; then
    files+=(bridge/probe bridge/libpanther_camera_vdi.z.so)
    if [[ $driver == 1 ]]; then
        if [[ $kit == 1 ]]; then
            LC_ALL=C grep -aq 'kit-cp2a' "$d/bridge/probe"
            LC_ALL=C grep -aq 'kit_ready=cp2a' "$d/bridge/probe"
            LC_ALL=C grep -aq 'pantherCameraKitCp2a' "$d/bridge/libpanther_camera_vdi.z.so"
            if LC_ALL=C grep -aq 'pantherCameraKitStream' "$d/bridge/libpanther_camera_vdi.z.so"; then
                [[ $stream == 1 ]]
            else
                [[ $stream == 0 ]]
            fi
            cp tools/camera/host/kit-device.sh "$d/"
            files+=(kit-device.sh)
        else
            LC_ALL=C grep -aq 'driver_source=cp2a' "$d/bridge/probe"
            LC_ALL=C grep -aq 'driver_cp2a=' "$d/bridge/probe"
        fi
        if [[ $binder == 1 ]]; then
            for role in host client; do LC_ALL=C grep -aq "binder-cp2a-$role" "$d/bridge/probe"; done
            LC_ALL=C grep -aq 'cp2a-repeat' "$d/bridge/camera-pair"
            files+=(bridge/camera-pair)
        elif [[ $repeat == 1 && $kit == 0 ]]; then
            LC_ALL=C grep -aq 'driver-cp2a-repeat' "$d/bridge/probe"
        fi
        shasum -a256 "$d/bridge/camera_host_config.hcb" |grep '^0afaeea4a2248d93f5b14570132aea57f3f7f6a159fa6cb2861a9bfc654a90db '
        files+=(bridge/camera_host_config.hcb)
    fi
fi
if [[ ${HWL_COMPILER:-0} == 1 ]]; then
    "$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror \
        -fPIC -shared -Wl,-z,defs,-soname,libandroid.so tools/camera/hwl_sharedmem.c -o "$d/compiler/libandroid.so"
    files+=(compiler/libedgetpu_tflite_compiler.so compiler/hwl-compiler.so compiler/libandroid.so)
fi
if [[ ${HWL_MAPPER:-0} == 1 ]]; then
    bash tools/camera/build-hwl-allocator.sh "$d/mapper"
    files+=(mapper/hwl-allocator.so mapper/mapper.pixel.so mapper/arm.graphics-V1-ndk.so
           mapper/android.hardware.graphics.allocator-aidl-impl.so)
fi
if [[ $# -gt 2 ]]; then
    [[ $3 == --config || -n $mode ]]
    LC_ALL=C shasum -a256 "$d/hwl-config.tar" | grep '^bd2d8cb07772e39bfbcb34f6ea3b33a30489e8b4935be72177444086f54a589c '
    files+=(hwl-config.tar)
fi
if [[ ( $mode == --binderfs || $mode == --mali ) && ${HWL_LOCAL_SENSOR:-0} = 1 ]]; then
    bash tools/gnss/build-offline-sensor.sh "$d" "${VENDOR_IMG:-out/p2-meta/images/vendor.img}" >"$d/build-camera-sensor.log"
    files+=(offline-sensor.so)
fi
if [[ $mode == --mali && ${HWL_EDGE_RUNTIME:-0} = 1 ]]; then
    LC_ALL=C shasum -a256 "$d/hwl-edge.tar" | grep '^0b52a8d1c01195e7309c5f3745d4816c3380747f89682767d0682a29141169d4 '
    files+=(hwl-edge.tar)
fi
if [[ ${HWL_JANEIRO:-0} == 1 ]]; then
    [[ $mode == --mali && ${HWL_EDGE_RUNTIME:-0} == 1 && ${HWL_LOCAL_SENSOR:-0} == 1 ]]
    PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" python3 tools/camera/janeiro_check.py \
        "$d/janeiro" out/p2-meta/images out/p1-kernel/link02/Module.symvers
    cp tools/camera/janeiro-device.sh "$d/"
    files+=(janeiro/janeiro.ko janeiro/edgetpu-janeiro.fw janeiro-device.sh)
    mode=--janeiro
fi
reuse=${HWL_REUSE_BOOT:-}
if [[ -n "$reuse" ]]; then
    [[ $mode == --janeiro && $reuse =~ ^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$ ]]
fi
if [[ ${HWL_GXP:-0} == 1 ]]; then
    [[ $mode == --janeiro ]]
    PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" python3 tools/camera/gxp_check.py \
        "$d" out/p2-meta/images out/p1-kernel/link02/Module.symvers
    cp tools/camera/gxp-device.sh "$d/"
    files+=(gxp/gxp.ko gxp/gxp_fw_core{0,1,2,3} gxp-device.sh)
fi
if [[ $serial == --check ]]; then exit 0; fi
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/cp2a.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/cp2a\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
for f in "${files[@]}"; do
    hash=$(LC_ALL=C shasum -a256 "$d/$f"|cut -d' ' -f1)
    hdc -t "$serial" file send "$d/$f" "$dir/${f##*/}"
    phone "sha256sum $dir/${f##*/}"|grep "^$hash "
done
phone "kit_stream=$stream; kit_live=$live; bridge_kit=$kit; bridge_binder=$binder; bridge_driver=$driver; bridge_repeat=$repeat; bridge_preview=$frames; bridge_config=${HWL_CONFIGURE:-0}; mode=$mode; reuse=$reuse; cd $dir && mkdir work && cd work && tar xf ../runtime.tar || exit 1; $(cat tools/camera/hwl-device.sh)" |
    tr -d '\r' | tee "$d/hwl.log"
checks=()
if [[ $kit == 1 ]]; then checks+=(--kit); fi
if [[ $stream == 1 ]]; then checks+=(--stream); fi
if [[ $frames == 8 ]]; then checks+=(--burst); fi
if [[ ${HWL_GXP:-0} == 1 ]]; then checks+=(--gxp); fi
if [[ ${HWL_CL_SEGMENTER:-0} == 1 ]]; then checks+=(--cl); fi
if [[ ${HWL_METADATA:-0} == 1 ]]; then checks+=(--metadata); fi
if [[ ${HWL_SESSION:-0} == 1 ]]; then checks+=(--session); fi
if [[ ${HWL_MAPPER:-0} == 1 ]]; then checks+=(--mapper); fi
if [[ ${HWL_CONFIGURE:-0} == 1 ]]; then checks+=(--configure); fi
if [[ ${HWL_FRAME:-0} == 1 || ${HWL_PREVIEW:-0} == 1 ]]; then checks+=(--frame); fi
python3 tools/camera/hwl.py "$d/hwl.log" "${mode:-${3:-}}" ${checks[@]+"${checks[@]}"}
if [[ $kit == 1 ]]; then
    kit_args=()
    if [[ $stream == 1 ]]; then kit_args+=(--stream); fi
    if [[ $live == 1 ]]; then kit_args+=(--live); fi
    python3 -B tools/camera/bridge/check_kit.py "$d/hwl.log" ${kit_args[@]+"${kit_args[@]}"}
elif [[ $binder == 1 ]]; then
    python3 tools/camera/bridge/check_driver.py "$d/hwl.log" --repeat --binder
elif [[ $driver == 1 ]]; then
    python3 tools/camera/bridge/check_driver.py "$d/hwl.log" "$repeat"
elif [[ ${HWL_BRIDGE:-0} == 1 ]]; then
    python3 tools/camera/bridge/check.py "$d/hwl.log" "${HWL_CONFIGURE:-0}" "$frames" "$repeat"
fi
