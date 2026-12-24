#!/bin/bash
# Isolated build of SecondaryRender. No source, profile or installed package changes.
set -euo pipefail
umask 077
if [[ ${IJK_LOOPBACK:-0} == 1 && -z ${VIDEO_CLIP:-} ]]; then
  echo 'Loopback testing requires VIDEO_CLIP' >&2
  exit 2
fi
src=${IJK_ROOT:?absolute path to OHBili-SecondaryRender}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d /private/tmp/ohbili-fit.XXXXXXXX)
echo "$work"
cp -R "$src"/{AppScope,entry,hvigor,lib,oh_modules,build-profile.json5,hvigorfile.ts,oh-package*.json5} "$work/"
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
  python3 "$src/tests/check_render.py" "$hap"
fi
echo "$hap"
