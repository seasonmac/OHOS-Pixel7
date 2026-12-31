#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-live
build() {
    name=$1
    shift
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
        -std=c11 -O2 -Wall -Wextra -Werror "tools/graphics/$name.c" "$@" -o "out/p1-live/$name"
}
build gles -lEGL -lGLESv3
build vk -lvulkan
