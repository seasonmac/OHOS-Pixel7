#!/bin/bash
set -euo pipefail
export LC_ALL=C
out=${1:?output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p "$out"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
  -std=c11 -Wall -Wextra -Werror -O2 -s "$(dirname "$0")/broker_check.c" -o "$out/broker-check"
"$sdk/llvm/bin/llvm-readelf" -d "$out/broker-check" | grep NEEDED
shasum -a256 "$out/broker-check"
