#!/bin/bash
set -euo pipefail
export LC_ALL=C
src=$(cd "$(dirname "$0")" && pwd)
ref=${1:?OHOS camera header tree}
out=${2:?output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/*; rmdir "$tmp"' EXIT
ninja="$ref/out/panther/obj/drivers/peripheral/camera/hdi_service/v1_0/camera_host_service_1.0.ninja"
flags=()
if [[ ${HWL_KIT_STREAM:-0} == 1 ]]; then
    [[ ${HWL_KIT_DISPLAY:-0} == 0 && ( ${HWL_KIT_CP2A:-0} == 1 || ${HWL_KIT_SYNTH:-0} == 1 ) ]]
    flags+=(-DHWL_KIT_STREAM)
fi
while read -r flag; do
    dir="$ref/out/panther/${flag#-I}"
    if [[ -d $dir ]]; then flags+=(-isystem "$dir"); fi
done < <(sed -n 's/^include_dirs = //p' "$ninja" | tr ' ' '\n')
libs=()
preview_libs=()
if [[ ${HWL_PREVIEW:-0} == 1 ]]; then
    flags+=(-DHWL_PREVIEW)
    preview_libs+=(chipset-sdk-sp/libsurface.z.so chipset-sdk/libbuffer_producer_sequenceable_1.0.z.so)
fi
if [[ ${HWL_KIT_DISPLAY:-0} == 1 ]]; then
    [[ ${HWL_KIT_SYNTH:-0} == 1 ]]
    flags+=(-DHWL_KIT_DISPLAY)
fi
if [[ ${HWL_KIT_CP2A:-0} == 1 ]]; then
    [[ ${HWL_ENUM_ONLY:-0} == 0 && ${HWL_PREVIEW:-0} == 1 && ${HWL_DRIVER_BINDER:-0} == 0 && ${HWL_KIT_SYNTH:-0} == 0 ]]
    flags+=(-DHWL_KIT_CP2A)
fi
if [[ ${HWL_KIT_SYNTH:-0} == 1 ]]; then
    [[ ${HWL_ENUM_ONLY:-0} == 0 && ${HWL_PREVIEW:-0} == 1 && ${HWL_DRIVER_BINDER:-0} == 0 ]]
    flags+=(-DHWL_KIT_SYNTH)
fi
if [[ ${HWL_ENUM_ONLY:-0} == 1 || ${HWL_KIT_SYNTH:-0} == 1 || ${HWL_KIT_CP2A:-0} == 1 ]]; then
    [[ ${HWL_PREVIEW:-0} == 1 && ${HWL_DRIVER_BINDER:-0} == 0 ]]
    ohos="${CAMERA_OHOS_HEADERS:-out/p1-preset/live/ohos}"
    core="$ohos/drivers/hdf_core"
    "$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
        -DCHECK_PREVIEW -Wall -Wextra -Werror "$src/../list.cpp" -lohcamera -o "$out/list"
    flags+=(-DHWL_ENUM_HOST -idirafter "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
        -idirafter "$core/interfaces/inner_api/utils" -idirafter "$core/interfaces/inner_api/hdi"
        -idirafter "$core/interfaces/inner_api/host/shared" -idirafter "$core/adapter/uhdf2/ipc/include")
    preview_libs+=(chipset-sdk-sp/libhdi.z.so)
fi
if [[ ${HWL_DRIVER_BINDER:-0} == 1 ]]; then
    [[ ${HWL_PREVIEW:-0} == 1 ]]
    ohos=${CAMERA_OHOS_HEADERS:-out/p1-preset/live/ohos}
    gen="$ohos/out/panther/gen/drivers/interface"
    preview_libs+=(chipset-sdk-sp/libdisplay_buffer_proxy_1.0.z.so chipset-sdk-sp/libdisplay_buffer_proxy_1.4.z.so chipset-sdk-sp/libhdi.z.so)
    for ver in 0 4; do
        stub=libdisplay_buffer_stub_1.$ver.z.so
        "$debugfs" -R "dump /lib64/$stub $tmp/$stub" "${VENDOR_IMG:-out/trio2/gnss01/vendor.img}"
        libs+=("$tmp/$stub")
    done
    flags+=(-DHWL_DRIVER_BINDER -idirafter "$ohos/drivers/hdf_core/interfaces/inner_api/hdi"
        -idirafter "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
        -idirafter "$ohos/drivers/hdf_core/adapter/uhdf2/ipc/include"
        -idirafter "$gen" -idirafter "$gen/display/buffer"
        "$src/private_allocator.cpp" -Wl,--export-dynamic-symbol=_ZN4OHOS3HDI7Display6Buffer4V1_010IAllocator3GetEb
        -Wl,--export-dynamic-symbol=_ZN4OHOS3HDI7Display6Buffer4V1_410IAllocator3GetEb)
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
        -std=c11 -O2 -Wall -Wextra -Werror "$src/binder_pair.c" -o "$out/camera-pair"
fi
for lib in ${preview_libs[@]+"${preview_libs[@]}"} platformsdk/libipc_single.z.so chipset-sdk-sp/libhdf_ipc_adapter.z.so chipset-sdk-sp/libhdf_utils.z.so chipset-sdk/libmetadata.z.so chipset-sdk-sp/libhdf_host.z.so chipset-sdk-sp/libc++.so chipset-sdk-sp/libutils.z.so; do
    path="$tmp/${lib##*/}"
    "$debugfs" -R "dump /system/lib64/$lib $path" "$img"
    libs+=("$path")
done
shasum -a256 "$tmp/libhdf_host.z.so" | grep '^5d2ee26242ea481df6ddd261ed326c72b5cb91e81fff79d9898188587fb7010f '
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -nostdlib++ \
    -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__ -DHITRACE_LOG_ENABLED \
    "${flags[@]}" "$src/probe.cpp" "${libs[@]}" -Wl,-z,defs,-rpath,/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk \
    -o "$out/probe"
