#!/bin/bash
# Build with the same spatial and color calibrations as DevProbe.
set -euo pipefail
out=${1:?output directory}
mkdir -p "$out"
python3 tools/power/scene_calibration.py "$out/calibration.h"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -I"$out" -Wall -Wextra -Werror -O2 tools/power/scene.c -o "$out/scene"
