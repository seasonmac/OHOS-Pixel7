#!/bin/bash
# Inputs: git archive of applications/standard/launcher and a tar.gz of
# out/panther/obj/interface/{api,sdk-js/ets_component}, plus the reference HAP.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
folder=$(mktemp -d /private/tmp/panther-launch.XXXXXXXX)
echo "$folder"
mkdir "$folder/src" "$folder/sdk" "$folder/decl"
tar -xzf "$1" -C "$folder/src"
tar -xzf "$2" -C "$folder/decl"
cp "$3" "$folder/before.hap"
cd "$folder/src"
for patchfile in launcher.patch launcher-rotation.patch; do
    patch -p1 < "$here/$patchfile"
done
studio=${STUDIO:-/Applications/DevEco-Studio.app/Contents}
export JAVA_HOME="$studio/jbr/Contents/Home" DEVECO_SDK_HOME="$studio/sdk"
export PATH="$studio/tools/node/bin:$JAVA_HOME/bin:$studio/tools/ohpm/bin:$PATH"
sdkbase=${OHOS_BASE_SDK_HOME:-$HOME/Library/OpenHarmony/Sdk}
cp -cR "$sdkbase/20" "$folder/sdk/20"
cp -R "$sdkbase/licenses" "$folder/sdk/"
export OHOS_BASE_SDK_HOME="$folder/sdk"
sdk="$folder/sdk/20/ets"
cp -R "$folder/decl/api/" "$sdk/api/"
for comp in component build-tools/ets-loader/declarations; do
    cp "$folder/decl/sdk-js/ets_component/"{form_component,remote_window}.d.ts "$sdk/$comp/"
done
printf 'sdk.dir=%s\n' "$folder/sdk" >local.properties
printf '{"modelVersion":"5.0.1","dependencies":{}}\n' >hvigor/hvigor-config.json5
python3 - <<'PY'
import json
from pathlib import Path
for f in Path('.').glob('**/oh-package.json5'):
    if f.parent == Path('.'):
        continue
    for name, rel in json.loads(f.read_text()).get('dependencies', {}).items():
        source = (f.parent/rel).resolve(strict=True)
        source.relative_to(Path.cwd())
        dst = f.parent/'oh_modules'/name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(source)
PY
"$studio/tools/hvigor/bin/hvigorw" assembleHap --mode module -p module=phone_launcher@default \
    -p product=default -p buildMode=release --no-daemon --offline
cp product/phone/build/default/outputs/default/phone_launcher-default-signed.hap "$folder/after.hap"
cd "$folder"
for x in before after; do
    java -jar "$sdkbase/20/toolchains/lib/hap-sign-tool.jar" verify-app \
        -inFile "$x.hap" -outCertChain "$x.cer" -outProfile "$x.p7b"
done
cmp before.cer after.cer
cmp before.p7b after.p7b
PYTHONPATH="$here/../../../scripts" python3 - <<'PY'
from pathlib import Path
from rotation_incremental import compare
compare(Path('before.hap').read_bytes(), Path('after.hap').read_bytes())
PY
shasum -a 256 after.hap
