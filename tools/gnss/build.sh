#!/bin/bash
set -euo pipefail
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
out=${1:?output executable}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 \
  -Wall -Wextra -Werror -O2 "$(dirname "$0")/vendor_probe.c" -ldl -o "$out"
LC_ALL=C shasum -a256 "$out"
