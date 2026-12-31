#!/bin/bash
set -euo pipefail
export LC_ALL=C
work=${2:?new build directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
bash tools/fingerprint/touch/build.sh "$@"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -D_GNU_SOURCE \
    -O2 -Wall -Wextra -Werror -I"$work" -c tools/fingerprint/touch/region.c -o "$work/region.o"
"$sdk/llvm/bin/llvm-ar" rcs "$work/libpanther_fth_region.a" "$work/region.o"
shasum -a256 "$work/libpanther_fth_region.a"
