#!/bin/bash
# Offline, unsigned status-only application. Keep the source DevProbe project untouched.
set -euo pipefail
umask 077
src=$(cd "$(dirname "$0")" && pwd)
out=${1:?new output directory}
mkdir "$out"
out=$(cd "$out" && pwd)
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export JAVA_HOME="$studio/jbr/Contents/Home" DEVECO_SDK_HOME="$studio/sdk"
export OHOS_BASE_SDK_HOME="${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}"
export PATH="$studio/tools/node/bin:$JAVA_HOME/bin:$studio/tools/ohpm/bin:$PATH"
tmp=$(mktemp -d /private/tmp/panther-iam.XXXXXXXX)
echo "work=$tmp"
python3 - "$src" "$tmp/app" <<'PY'
import json, shutil, sys
from pathlib import Path
src, app = map(Path, sys.argv[1:])
shutil.copytree(src.parents[1]/'devprobe/app', app, ignore=shutil.ignore_patterns('ets'))
main = app/'entry/src/main'
(main/'ets/pages').mkdir(parents=True)
shutil.copyfile(src/'Index.ets', main/'ets/pages/Index.ets')
shutil.copyfile(src/'EntryAbility.ets', main/'ets/EntryAbility.ets')
(main/'resources/base/profile/main_pages.json').write_text(json.dumps({'src':['pages/Index']}))
manifest = main/'module.json5'
obj = json.loads(manifest.read_text())
obj['module']['requestPermissions'] = [{'name':'ohos.permission.ACCESS_BIOMETRIC'}]
manifest.write_text(json.dumps(obj))
PY
cd "$tmp/app"
"$studio/tools/hvigor/bin/hvigorw" assembleHap --mode module -p module=entry@default -p product=default -p buildMode=debug --no-daemon --offline
hap=entry/build/default/outputs/default/entry-default-unsigned.hap
python3 "$src/check.py" "$hap"
WITH_USERIAM=1 python3 "$src/../../devprobe/check.py" "$hap"
cp "$hap" "$out/availability-unsigned.hap"
echo "$out/availability-unsigned.hap"
