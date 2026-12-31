#!/bin/bash
# Query only public UserAuth status. Never replace an installed DevProbe.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB panther serial}
hap=${2:?signed HAP}
out=${3:?new output directory}
bundle=org.panther.devprobe
src=$(cd "$(dirname "$0")" && pwd)
phone() { hdc -t "$serial" shell "$1" |tr -d '\r'; }
python3 -B "$src/check.py" "$hap"
WITH_USERIAM=1 python3 -B "$src/../../devprobe/check.py" "$hap"
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
absent() {
    phone 'bm dump -a' |awk '/com\.ohos\.launcher/{ok=1} /org\.panther\.devprobe/{used=1} END{exit !(ok && !used)}'
}
absent
mkdir "$out"
shasum -a256 "$hap" >"$out/hap.sha256"
hdc -t "$serial" install "$hap" |tee "$out/install.log" |grep 'install bundle successfully'
cleanup() {
    hdc -t "$serial" uninstall "$bundle" |tee "$out/uninstall.log" |grep 'uninstall bundle successfully'
    absent
}
trap cleanup EXIT
phone "aa start -b $bundle -a EntryAbility -W" |tee "$out/start.log" |grep 'start ability successfully'
pid=$(phone "pidof $bundle" |tr -d '[:space:]')
[[ $pid =~ ^[0-9]+$ ]]
for i in {1..8}; do
    sleep 1
    phone "hilog -x -P $pid -T PantherIAM" >"$out/live.log"
    if grep -q 'complete=true$' "$out/live.log"; then break; fi
done
cat "$out/live.log"
grep -q 'core=true$' "$out/live.log"
grep -q 'pinControl=recognized$' "$out/live.log"
for n in 1 2 3 4; do
    test "$(grep -Ec "fpATL$n=(available|12500005|12500006|12500010|12500013)$" "$out/live.log")" = 1
done
grep -q 'complete=true$' "$out/live.log"
