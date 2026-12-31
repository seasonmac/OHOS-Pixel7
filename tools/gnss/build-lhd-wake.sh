#!/bin/bash
set -eu
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
host=${NDK_HOST_TAG:-darwin-x86_64}
cc="$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang"
"$cc" -std=c11 -Wall -Wextra -Werror -O2 -s -fPIC -shared -Wl,-z,defs,-soname,libhardware_legacy.so \
    "$(dirname "$0")/lhd_wake.c" -o "${1:?output shared library}"
LC_ALL=C shasum -a256 "$1"
