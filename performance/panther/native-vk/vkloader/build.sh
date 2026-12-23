#!/usr/bin/env bash
set -euo pipefail
: "${SDK:?OHOS native SDK}"
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d "$PWD/vulkan.XXXXXXXX")
cc=("$SDK/llvm/bin/clang" --target=aarch64-linux-ohos "--sysroot=$SDK/sysroot" -O2)
"${cc[@]}" -fPIC -shared -Wl,-z,defs,-soname,libpanther_icd.so -o "$work/libpanther_icd.so" "$src/icd.c" -ldl
cp "$src/panther.json" "$work/"
"${cc[@]}" -DWSI -o "$work/wsisystem" "$src/enum.c" -lvulkan -limage_receiver -lohimage -lnative_window -lnative_buffer
"${cc[@]}" -o "$work/vkenum" "$src/enum.c" -lvulkan
echo "$work"
