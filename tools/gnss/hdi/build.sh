#!/bin/bash
set -euo pipefail
export LC_ALL=C
out=${1:?private work dir}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ohos=${GNSS_OHOS_HEADERS:-out/p1-preset/live/ohos}
header=${GNSS_VENDOR_HEADER:-out/cp2a/location_vendor_lib.h}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
src=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/*.so; rmdir "$tmp"' EXIT
libs=()
while read -r hash path; do
    file=$tmp/${path##*/}
    "$debugfs" -R "dump $path $file" "$img"
    test "$(shasum -a256 "$file"|cut -d" " -f1)" = "$hash"
    libs+=("$file")
done <"$src/system.sha256"
gen=$ohos/out/panther/gen/drivers/interface
hdf=$ohos/drivers/hdf_core/interfaces/inner_api
test "$(shasum -a256 "$header"|cut -d" " -f1)" = f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5
(cd "$gen/location/gnss/v2_0" && shasum -a256 -c <<'HASH'
2e257572a7e012ca0279446d6002f7f8d566795d3f4d3d454461a0f95ffca425  ignss_interface.h
6e01e386bbfb1d63ff821787b6e14b65eab8ec213d4b453b0124462bc1d6e871  gnss_types.h
HASH
)
cc=("$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17
    -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti -nostdlib++ -I"$(dirname "$header")")
source_file=$src/probe.cpp
program=$out/gnss-hdi
if [[ ${GNSS_DISCOVERY_ONLY:-0} == 1 ]]; then
    [[ ${GNSS_SESSION_TEST:-0} == 0 ]] || exit 2
    params=${GNSS_PARAMS_HEADERS:-out/p2-meta/vendor-src/base/startup/init/interfaces/innerkits/include/syspara}
    test "$(shasum -a256 "$params/parameters.h"|cut -d" " -f1)" = 4ab650637a013fccb5fb3caa93b80bbfc9aaac22c98908513a15b049eaa83e67
    test "$(shasum -a256 "$hdf/hdi/idevmgr_hdi.h"|cut -d" " -f1)" = 53ef27df56c392fd62f8c7238e7979e87e3b1c8f08212cd801f7ee1f4650fef7
    "$debugfs" -R "dump /system/lib64/chipset-sdk-sp/libbegetutil.z.so $tmp/libbegetutil.z.so" "$img"
    test "$(shasum -a256 "$tmp/libbegetutil.z.so"|cut -d" " -f1)" = d22bd9210eaaf3805d7c0e3cd9fc86ff540518b8e2c51e1f360171ff656b2cdb
    cc+=(-isystem "$params")
    libs+=("$tmp/libbegetutil.z.so")
    source_file=$src/../framework/discovery.cpp
    program=$out/gnss-discovery
else
    "${cc[@]}" -shared -fPIC -fvisibility=hidden -Wl,-z,defs,-soname,vendorGnssAdapter.so \
        "$src/../adapter.cpp" -o "$out/vendorGnssAdapter.so"
fi
if [[ ${GNSS_SESSION_TEST:-0} == 1 ]]; then
    cc+=(-DSESSION_TEST -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__
        -isystem "$gen/location/gnss" -isystem "$ohos/drivers/hdf_core/adapter/uhdf2/ipc/include"
        -Wl,-rpath,/system/lib64/platformsdk)
    "$debugfs" -R "dump /system/lib64/platformsdk/libipc_single.z.so $tmp/libipc_single.z.so" "$img"
    test "$(shasum -a256 "$tmp/libipc_single.z.so"|cut -d" " -f1)" = 6aeaa57a0cb2e587b31b6252eca924da60e1fd6aeabe140b510fb6ab6b4fe0dd
    libs+=("$tmp/libipc_single.z.so")
fi
"${cc[@]}" -isystem "$gen" -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" -isystem "$hdf/core" -isystem "$hdf/utils" \
    -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" \
    "$source_file" "${libs[@]}" -ldl -Wl,-z,defs,-rpath,/system/lib64/chipset-sdk-sp \
    -o "$program"
"$sdk/llvm/bin/llvm-readelf" -d "$program" |grep NEEDED
