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
"${cc[@]}" -shared -fPIC -fvisibility=hidden -Wl,-z,defs,-soname,vendorGnssAdapter.so \
    "$src/../adapter.cpp" -o "$out/vendorGnssAdapter.so"
"${cc[@]}" -isystem "$gen" -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" -isystem "$hdf/core" -isystem "$hdf/utils" \
    -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" \
    "$src/probe.cpp" "${libs[@]}" -ldl -Wl,-z,defs,-rpath,/system/lib64/chipset-sdk-sp \
    -o "$out/gnss-hdi"
"$sdk/llvm/bin/llvm-readelf" -d "$out/gnss-hdi" |grep NEEDED
