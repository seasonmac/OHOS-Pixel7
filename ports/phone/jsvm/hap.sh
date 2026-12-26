set -eu
src=../../tools/devprobe
mkdir -p hap
cp -R "$src/app" hap/
for file in build.sh sdk-sign.sh check.py app/AppScope/app.json5; do sed 's/org.panther.devprobe/org.panther.jsvmprobe/g' "$src/$file" > "hap/$file"; done
sed -i '' 's/if os.environ.get(.*WITH_SPEAKER.*:/if BUNDLE == "org.panther.jsvmprobe":/' hap/check.py
main=hap/app/entry/src/main
python3 - "$main/module.json5" <<'PY'
import sys,json
p=sys.argv[1];m=json.load(open(p));m['module'].pop('requestPermissions',None);open(p,'w').write(json.dumps(m))
PY
cat > "$main/ets/pages/Index.ets" <<'END'
import js from 'libpantherjs.so'
import hilog from '@ohos.hilog'
@Entry
@Component
struct Index {
  @State message: string = 'JSVM'
  aboutToAppear(): void {
    hilog.info(0x125, 'PantherJSVM', 'cap=%{public}s', String(canIUse('SystemCapability.ArkCompiler.JSVM')))
    const rc: number = js.run()
    this.message = rc === 0 ? 'JSVM PASS 3/3' : 'JSVM error ' + rc
  }
  build() { Column() { Text(this.message).fontSize(24) }.width('100%').height('100%').justifyContent(FlexAlign.Center) }
}
END
mkdir -p hap/app/entry/libs/arm64-v8a
N=$HOME/Library/OpenHarmony/Sdk/23/native
"$N/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$N/sysroot" -std=c++17 -static-libstdc++ -DHAP -fPIC -shared -O2 probe.cpp addon.cpp -ljsvm -lace_napi.z -lhilog_ndk.z -o hap/app/entry/libs/arm64-v8a/libpantherjs.so
bash hap/build.sh > hap-build.log 2>&1
bash hap/sdk-sign.sh "$(tail -1 hap-build.log)" > sign.log 2>&1
cp "$(tail -1 sign.log)" test.hap
