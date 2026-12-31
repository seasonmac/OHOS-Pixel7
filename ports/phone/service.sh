#!/usr/bin/env bash
# Link the daemon and its audio provider from the same interface definitions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(cd "${1:?out/panther}" && pwd)
qwen=${2:?path to rebuilt libsa30_qwen.so}
echo "fbd49c78131562ca311480799b900617cf164c7b3de29176acbc35df9d5d79a3  $qwen" | sha256sum -c -
dir=$(mktemp -d "$out/p0-service.XXXXXXXX")
cp -R "$here/service/." "$dir/"
cp "$qwen" "$dir/libsa30_qwen.so"
cd "$out"
d=${dir##*/}
export PATH="$out/../../prebuilts/python/linux-x86/current/bin:$PATH"
python3 - "$d" <<'PY'
import pathlib,subprocess,sys
d=pathlib.Path(sys.argv[1])
cc=pathlib.Path('obj/foundation/multimedia/av_codec/services/engine/codec/video/fcodec/fcodec.ninja').read_text().split('build ')[0]
cc=cc.replace('include_dirs = ',f'include_dirs = -I{d}/video -I../../foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include ')
import re
rule=re.search(r'^rule cxx\n(?:  .*\n)+',pathlib.Path('toolchain.ninja').read_text(),re.M)[0]
(d/'pool.ninja').write_text(f'builddir = {d}\n'+rule+cc+f'build {d}/video/video_pool.o: cxx {d}/video/video_pool.cpp\n')
subprocess.run(['../../prebuilts/build-tools/linux-x86/bin/ninja','-f',d/'pool.ninja'],check=True)
PY
python3 -B "$d/compile.py" -o libsa30_audio.z.so "$d/system/audio.cpp"
daemon_flags=()
if [[ ${SA30_ALIGN_PCM:-0} == 1 ]]; then
    daemon_flags+=(-D SA30_ALIGN_PCM)
fi
python3 -B "$d/compile.py" "${daemon_flags[@]}" -o sa30d "$d/runtime/main.cpp" "$d/system/dispatch.cpp" \
    --lib "$d/video/video_pool.o" --lib graphic/graphic_surface/libsurface.z.so \
    --lib graphic/graphic_surface/libsync_fence.z.so --lib "$d/libsa30_qwen.so"
echo "$dir"
