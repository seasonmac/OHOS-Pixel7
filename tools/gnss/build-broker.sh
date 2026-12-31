#!/bin/bash
set -euo pipefail
d=${1:?private CP2A build directory}
out=${2:?vendor overlay directory}
src=$(dirname "$0")
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
flags=(--target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2 -s)
mkdir -p "$out/lib64" "$out/bin/panther_gnss"
test "$(LC_ALL=C shasum -a256 "$d/location_vendor_lib.h" | cut -d' ' -f1)" = f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5
case "${GNSS_BROKER_MODE:-single}" in
    single) mode=(-UGNSS_MULTI_SESSION) ;;
    multi) mode=(-DGNSS_MULTI_SESSION) ;;
    *) echo 'GNSS_BROKER_MODE must be single or multi' >&2; exit 2 ;;
esac
"$sdk/llvm/bin/clang" "${flags[@]}" "${mode[@]}" -std=c11 "$src/broker.c" -o "$out/bin/panther_gnss/broker"
"$sdk/llvm/bin/clang++" "${flags[@]}" -std=c++17 -fno-exceptions -fno-rtti -nostdlib++ -I"$d" \
    -DGNSS_BROKER -shared -fPIC -fvisibility=hidden -Wl,-z,defs,-soname,vendorGnssAdapter.so \
    "$src/adapter.cpp" -o "$out/lib64/vendorGnssAdapter.so"
