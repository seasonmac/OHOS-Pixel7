#!/bin/bash
# CP2A private inputs only. Do not start vendor services.
set -euo pipefail
serial=${1:?panther USB serial}
d=${2:?private archive directory}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
extra=()
mode=
if [[ $# -gt 2 && ( $3 == --lwis || $3 == --binderfs ) ]]; then
    inc=${LWIS_INCLUDE:-out/p1-camera}
    LC_ALL=C shasum -a256 "$inc/lwis_commands.h" | grep '^bea220cdbfbf5aa62220b35378ef0c2b5f1ce34ad06334f100e7bdd255aa6fe3 '
    extra=(-DWITH_LWIS -I"$inc" tools/camera/hwl_lwis.c)
    mode=$3
fi
host=${NDK_HOST_TAG:-darwin-x86_64}
"$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror -Wl,--export-dynamic -s tools/camera/hwl.c tools/camera/hwl_trace.c ${extra[@]+"${extra[@]}"} -ldl -llog -o "$d/hwl"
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
if [[ $# -gt 2 ]]; then
    [[ $3 == --config || -n $mode ]]
    LC_ALL=C shasum -a256 "$d/hwl-config.tar" | grep '^bd2d8cb07772e39bfbcb34f6ea3b33a30489e8b4935be72177444086f54a589c '
    files+=(hwl-config.tar)
fi
if [[ $mode == --binderfs && ${HWL_LOCAL_SENSOR:-0} = 1 ]]; then
    bash tools/gnss/build-offline-sensor.sh "$d" "${VENDOR_IMG:-out/p2-meta/images/vendor.img}" >"$d/build-camera-sensor.log"
    files+=(offline-sensor.so)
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
    hdc -t "$serial" file send "$d/$f" "$dir/$f"
    phone "sha256sum $dir/$f"|grep "^$hash "
done
phone "mode=$mode; cd $dir && mkdir work && cd work && tar xf ../runtime.tar || exit 1; $(cat tools/camera/hwl-device.sh)" |
    tr -d '\r' | tee "$d/hwl.log"
python3 tools/camera/hwl.py "$d/hwl.log" "${3:-}"
