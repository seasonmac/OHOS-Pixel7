#!/bin/bash
set -euo pipefail
export LC_ALL=C
d=${1:?private directory containing location_vendor_lib.h}
mode=${2:-installed}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
test "$(shasum -a256 "$d/location_vendor_lib.h" |cut -d' ' -f1)" = f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5
src=$(dirname "$0")
cc=("$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 -Wall -Wextra -Werror -O2 -s -fno-exceptions -fno-rtti -nostdlib++ -I"$d")
case "$mode" in
    installed) ;;
    isolated-test) cc+=(-DGNSS_TEST_DIR) ;;
    *) exit 2 ;;
esac
"${cc[@]}" -shared -fPIC -fvisibility=hidden -Wl,-z,defs,-soname,vendorGnssAdapter.so "$src/adapter.cpp" -o "$d/vendorGnssAdapter.so"
"${cc[@]}" "$src/adapter_probe.cpp" -ldl -o "$d/adapter-probe"
bash "$src/build-gps-client.sh" "$d/gps-client"
shasum -a256 "$d/vendorGnssAdapter.so" "$d/adapter-probe"
