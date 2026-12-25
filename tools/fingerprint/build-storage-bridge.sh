#!/bin/bash
set -euo pipefail
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
host=${NDK_HOST_TAG:-darwin-x86_64}
bin="$ndk/toolchains/llvm/prebuilt/$host/bin"
output=${1:?output shared library}
"$bin/aarch64-linux-android35-clang" -std=c11 -Wall -Wextra -Werror -O2 -s -fPIC \
    -fvisibility=hidden -shared -Wl,-z,defs,-z,now,-z,relro \
    "$(dirname "$0")/storage_bridge.c" -llog -o "$output"
"$bin/llvm-readelf" -h "$output" |grep 'Machine:.*AArch64'
"$bin/llvm-nm" -D --defined-only "$output"
LC_ALL=C shasum -a256 "$output"
