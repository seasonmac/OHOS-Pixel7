#!/bin/bash
# Isolated build of SecondaryRender. No source, profile or installed package changes.
set -euo pipefail
umask 077
if [[ ${IJK_EARLY_CLOCK:-0} == 1 && ${IJK_PCM_BLOCK_MS:-0} != 40 ]]; then exit 2; fi
if [[ ${IJK_LOOPBACK:-0} == 1 && -z ${VIDEO_CLIP:-} ]]; then
  echo 'Loopback testing requires VIDEO_CLIP' >&2
  exit 2
fi
if [[ ${IJK_PACE_TEST:-0} == 1 || ${IJK_FRAME_TRACE:-0} == 1 || -n ${IJK_GPU_SYNC:-} || ${IJK_PCM_TRACE:-0} == 1 || ${IJK_PCM_BLOCK_MS:-0} != 0 ]]; then
  if [[ -z ${IJK_CACHE:-} || -n ${IJK_SWR_HAR:-} || ${IJK_CONTROL:-0} == 1 ]]; then
    echo 'PCM options require a fresh IJK_CACHE build without IJK_SWR_HAR or IJK_CONTROL' >&2
    exit 2
  fi
fi
src=${IJK_ROOT:?absolute path to OHBili-SecondaryRender}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d /private/tmp/ohbili-fit.XXXXXXXX)
echo "$work"
if [[ -n ${IJK_CACHE:-} && -z ${IJK_SWR_HAR:-} && ${IJK_CONTROL:-0} != 1 ]]; then
  IJK_SWR_HAR="$work/ijk-swr.har"
  python3 "$here/ijk-swr.py" "$IJK_SWR_HAR"
fi
cp -R "$src"/{AppScope,entry,hvigor,lib,oh_modules,build-profile.json5,hvigorfile.ts,oh-package*.json5} "$work/"
if [[ -n ${IJK_SWR_HAR:-} ]]; then
  python3 - "$work" "$IJK_SWR_HAR" <<'PYTHON'
import sys, shutil, tarfile
from pathlib import Path
root = Path(sys.argv[1]).resolve()
lib = (root/'oh_modules/@ohos/ijkplayer/libs/arm64-v8a').resolve()
lib.relative_to(root)
with tarfile.open(sys.argv[2]) as har:
    def payload(name):
        return har.extractfile('package/libs/arm64-v8a/'+name).read()
    for path in lib.glob('*.so'):
        if path.name != 'libijkplayer.so' and path.read_bytes() != payload(path.name):
            raise ValueError('mismatched dependency: '+path.name)
    (lib/'libijkplayer.so').write_bytes(payload('libijkplayer.so'))
shutil.copyfile(sys.argv[2],root/'lib/ijkplayer.har')
PYTHON
  mkdir -p "$work/tests" "$work/native"
  cp "$src/tests/check_render.py" "$work/tests/"
  cp "$src/native/"{secondary,hardware_video}.cpp "$work/native/"
fi
if [[ ${IJK_CONTROL:-0} != 1 ]]; then
  patch -s -F0 -d "$work" -p1 < "$here/ohbili-fit.patch"
fi
if [[ ${IJK_RETRY:-1} == 1 && ${IJK_CONTROL:-0} != 1 ]]; then
  patch -s -F0 -d "$work" -p1 < "$here/ohbili-reconnect.patch"
fi
if [[ ${IJK_PROGRESS:-1} == 1 && ${IJK_CONTROL:-0} != 1 ]]; then
  patch -s -F0 -d "$work" -p1 < "$here/ohbili-progress.patch"
fi
sed -i '' 's/"compileSdkVersion": 12/"compileSdkVersion": 23/' "$work/build-profile.json5"
if [[ -n ${VIDEO_CLIP:-} ]]; then
  python3 "$here/offline.py" "$work" "$VIDEO_CLIP"
fi
cd "$work"
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export JAVA_HOME="$studio/jbr/Contents/Home" DEVECO_SDK_HOME="$studio/sdk"
export OHOS_BASE_SDK_HOME="${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}"
export PATH="$studio/tools/node/bin:$JAVA_HOME/bin:$studio/tools/ohpm/bin:$PATH"
"$studio/tools/hvigor/bin/hvigorw" assembleHap --mode module -p module=entry@default -p product=default --no-daemon --offline
hap="$work/entry/build/default/outputs/default/entry-default-unsigned.hap"
if [[ -n ${VIDEO_CLIP:-} ]]; then
  python3 "$here/../devprobe/check.py" "$hap"
else
  if [[ -n ${IJK_SWR_HAR:-} ]]; then
    python3 "$work/tests/check_render.py" "$hap"
  else
    python3 "$src/tests/check_render.py" "$hap"
  fi
fi
echo "$hap"
