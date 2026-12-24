#!/bin/bash
set -eu
cd "$(dirname "$0")"
sdk=${SDK:-$HOME/Library/OpenHarmony/Sdk/23/native}
mkdir -p ../../out/wifi
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
  -Wall -Wextra -Werror resolve.c -o ../../out/wifi/resolve
"$sdk/llvm/bin/llvm-readelf" -h ../../out/wifi/resolve | grep -E 'Machine:.*AArch64'
