set -eu
src=../../tools/devprobe
export OHOS_BASE_SDK_HOME="$PWD/sdk"
D=$OHOS_BASE_SDK_HOME/23
H=/Applications/DevEco-Studio.app/Contents/sdk/default/hms/ets
if [ ! -d "$D/ets" ];then
mkdir -p "$D"
for f in native js toolchains previewer;do ln -s "$HOME/Library/OpenHarmony/Sdk/23/$f" "$D/$f";done
cp -R "$HOME/Library/OpenHarmony/Sdk/23/ets" "$D/"
fi
cp "$H/api/@hms.collaboration.rcp.d.ts" "$D/ets/api/"
echo "import rcp from '@hms.collaboration.rcp'; export { rcp };" > "$D/ets/kits/@kit.RemoteCommunicationKit.d.ts"
cp "$H/build-tools/ets-loader/kit_configs/@kit.RemoteCommunicationKit.json" "$D/ets/build-tools/ets-loader/kit_configs/"
python3 sdk.py
mkdir -p hap
cp -R "$src/app" hap/
for file in build.sh sdk-sign.sh check.py app/AppScope/app.json5; do sed 's/org.panther.devprobe/org.panther.rcpprobe/g' "$src/$file" > "hap/$file"; done
sed -i '' -e 's/if os.environ.get(.*WITH_SPEAKER.*:/if BUNDLE == "org.panther.rcpprobe":/' -e "s/expected = \[\]/expected = ['ohos.permission.INTERNET']/" hap/check.py
main=hap/app/entry/src/main
python3 - "$main/module.json5" <<'PY'
import sys,json
p=sys.argv[1];m=json.load(open(p));m['module']['requestPermissions']=[dict(name='ohos.permission.INTERNET')];open(p,'w').write(json.dumps(m))
PY
cp Index.ets "$main/ets/pages/"
bash hap/build.sh > hap-build.log 2>&1
bash hap/sdk-sign.sh "$(tail -1 hap-build.log)" > sign.log 2>&1
cp "$(tail -1 sign.log)" test.hap
