#!/bin/bash
# Offline target build. No device, remote server, service registration or installation.
set -euo pipefail
export LC_ALL=C
root=${1:?CP3A root}
work=${2:?new output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ohos=${FP_OHOS_HEADERS:-out/p1-preset/live/ohos}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
src=$(cd "$(dirname "$0")" && pwd)
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
hdf=$ohos/drivers/hdf_core/interfaces/inner_api
(cd "$gen/v2_0" && shasum -a256 -c <<'HASH'
4c61e58fec8d508c8f3ab13b14202e4883507ac6da8b8c6fda67843240edf428  iall_in_one_executor.h
32ebda159d14ee87c526e81ffbdfc449164e02235b877978fb107d34b83debe9  iexecutor_callback.h
f5807b12edf19d353742a8367d194287b962540846e04c71fc53d8323e13bf90  ifingerprint_auth_interface.h
3a460585e6c547872cb1124fc68c8460102d0e73ae3bf1f5498a5207dbd9afd8  isa_command_callback.h
HASH
)
bash "$src/../build-display.sh" "$root" "$work"
mkdir "$work/link"
libs=()
while read -r hash path; do
    file=$work/link/${path##*/}
    "$debugfs" -R "dump $path $file" "$img"
    test "$(shasum -a256 "$file" |cut -d' ' -f1)" = "$hash"
    libs+=("$file")
done <"$src/system.sha256"
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
    -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti -nostdlib++ -I"$src/.." \
    -isystem "$gen" -isystem "$(dirname "$gen")" -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" \
    -isystem "$hdf/core" -isystem "$hdf/utils" -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" \
    "$src/probe.cpp" "$work/libpanther_sensor_info.a" "${libs[@]}" \
    -Wl,-z,defs,-z,now,-z,relro,-rpath,/system/lib64/chipset-sdk-sp -o "$work/fp-hdi"
"$sdk/llvm/bin/llvm-readelf" -d "$work/fp-hdi" |grep NEEDED
shasum -a256 "$work/fp-hdi"
