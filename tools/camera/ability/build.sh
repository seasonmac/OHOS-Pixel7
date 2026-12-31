#!/bin/bash
set -euo pipefail
export LC_ALL=C
src=$(cd "$(dirname "$0")" && pwd)
log=${1:?HWL metadata log}
out=${2:?output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
mkdir -p "$out"
python3 -B "$src/extract.py" "$log" "$out/ability.txt"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/libmetadata.z.so" "$tmp/libc++.so"; rmdir "$tmp"' EXIT
for lib in chipset-sdk/libmetadata.z.so chipset-sdk-sp/libc++.so; do
    "$debugfs" -R "dump /system/lib64/$lib $tmp/${lib##*/}" "$img"
done
(cd "$tmp" && shasum -a256 -c <<'SUM'
5e0108d4ed5e36c75087a46ccb7088487b88cb1e7ab235c1d6b51e77a61f0dfb  libmetadata.z.so
f839c97d9d2e0d121e293009e7c50857c6eb7583c5422d7a1929268c16cb5afd  libc++.so
SUM
)
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -nostdlib++ \
    "$src/probe.cpp" "$tmp/libmetadata.z.so" "$tmp/libc++.so" \
    -Wl,-z,defs,-rpath,/system/lib64/chipset-sdk:/system/lib64/chipset-sdk-sp \
    -o "$out/ability-probe"
"$sdk/llvm/bin/llvm-readelf" -d "$out/ability-probe" |grep NEEDED
