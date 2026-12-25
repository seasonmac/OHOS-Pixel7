#!/bin/bash
# Use the NDK source list and grammar generation rules without touching the SDK.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
out=${1:?new build directory}
mkdir "$out"
cp "$src"/spirv_host.{cpp,mk} "$out/"
cd "$out"
mkdir val util
make -j"${JOBS:-6}" -f spirv_host.mk SPVTOOLS_OUT_PATH=. \
    src="$ndk/sources/third_party/shaderc/third_party/spirv-tools" host
