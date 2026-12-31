#!/usr/bin/env bash
set -euo pipefail
vk=$(cd "$(dirname "$0")/../../performance/panther/native-vk" && pwd)
cd "${1:?out/panther}"
export PANTHER_SOURCE_PROFILE=phone24
for stage in skia gan loader; do
    dst=$(mktemp -d diag162.XXXXXXXX)
    case "$stage" in
        skia) cp "$vk"/skia/build.py "$dst/"; skia=$dst ;;
        gan) cp "$vk"/gan/{build.py,native.cpp} "$skia/gpu.ninja" "$dst/" ;;
        loader) cp "$vk/egl/loader.py" "$dst/build.py" ;;
    esac
    echo "$stage $dst"
    python3 "$dst/build.py"
    if [[ $stage == skia ]]; then
        python3 "$vk/skia/verify.py" thirdparty/skia/libskia_canvaskit.z.so "$dst/libskia_canvaskit.z.so"
    fi
done
