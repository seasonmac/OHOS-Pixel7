#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to the Android NDK root}"
host=${NDK_HOST:-darwin-x86_64}
dest=${1:?Pass an output directory}
mkdir -p "$dest"
"$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android33-clang" \
    -Wall -Wextra -Werror -O2 -I"$dest" load267.c -ldl -o "$dest/load267"
