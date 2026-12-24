#!/bin/bash
# Only use with this checkout's freshly installed, disposable DevProbe.
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?panther serial}
level=${2:?level 179, 30 or 7}
log=${3:?new capture path}
case "$level" in 179|30|7) ;; *) exit 2 ;; esac
test ! -e "$log"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
before=$(phone 'hidumper -s DisplayPowerManagerService')
grep -q 'Auto Adjust Brightness: OFF' <<<"$before"
if grep -q 'OverrideBrightness' <<<"$before"; then exit 1; fi
phone "aa force-stop org.panther.devprobe
power-shell wakeup
sleep 1
trap 'power-shell display -r' EXIT
power-shell display -o $level
sleep 1
aa start -b org.panther.devprobe -a EntryAbility --ps probe optical
sleep 1
p=\$(pidof org.panther.devprobe)
echo pid=\$p
test -n \"\$p\" || exit 1
for i in 1 2 3 4; do
    cat /sys/class/backlight/panel0-backlight/actual_brightness
    sleep 4
done
hilog -x -P \"\$p\" -T DevProbe |grep -E 'opt |load status|page ready'
hidumper -s SensorService -a '-o'" >"$log"
python3 tools/power/check_feedback.py "$log"
