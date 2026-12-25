#!/bin/bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
tools=${SPIRV_TOOLS:-"$ndk/shader-tools/darwin-x86_64"}
for stage in vert frag; do
    if [[ -n ${SPIRV_AS_VALIDATE:-} ]]; then
        "$SPIRV_AS_VALIDATE" "$src/gradient.$stage.spvasm" -o "$out/$stage.spv"
    else
        "$tools/spirv-as" --target-env vulkan1.0 "$src/gradient.$stage.spvasm" -o "$out/$stage.spv"
        "$tools/spirv-val" --target-env vulkan1.0 "$out/$stage.spv"
    fi
    python3 - "$out/$stage.spv" > "$out/$stage.inc" <<'PY'
import struct, sys
with open(sys.argv[1], 'rb') as f:
    print('{' + ','.join(hex(x) for x, in struct.iter_unpack('<I', f.read())) + '}')
PY
done
