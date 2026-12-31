#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
out=out/p1-live
mkdir -p "$out"
set -- --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2
"$sdk/llvm/bin/clang" "$@" tools/graphics/vsync.c -lnative_vsync -o "$out/vsync"
"$sdk/llvm/bin/clang++" "$@" -std=c++17 tools/graphics/mode.cpp -L"$out" \
  -lrender_service_client.z -o "$out/mode"
