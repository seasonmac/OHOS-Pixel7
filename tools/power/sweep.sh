#!/bin/bash
# Run on an idle panther with manual brightness and an unchanged foreground.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
out=${2:?new log directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir "$out"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
    -O2 -DPANEL_SWEEP scripts/panther-usf/sdk-sample.c -lohsensor -o "$out/sweep"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/sweep.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/sweep\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/sweep" "$dir/probe"
phone "sha256sum $dir/probe"|grep -F "$(shasum -a 256 "$out/sweep"|cut -d' ' -f1)"
before=$(phone 'hidumper -s DisplayPowerManagerService')
grep -q 'Auto Adjust Brightness: OFF' <<<"$before"
grep -q " Brightness=179$" <<<"$before"
if grep -q 'OverrideBrightness' <<<"$before"; then exit 1; fi
restore=''
if grep -q 'State=0 ' <<<"$before"; then restore='power-shell suspend'; fi
phone "chmod 700 $dir/probe || exit 1
power-shell wakeup
sleep 2
dump(){ hidumper -s DisplayPowerManagerService; }
dump
trap 'power-shell display -r; sleep 1; dump; $restore' EXIT
$dir/probe & p=\$!
for b in 179 30 7 179 7 30 179; do
    echo step=\$b
    power-shell display -o \$b
    sleep 3
done
wait \$p
echo rc=\$?" |tee "$out/sample.log"
grep -qx rc=0 "$out/sample.log"
python3 tools/power/check_feedback.py "$out/sample.log"
