#!/bin/bash
# Start only with the isolated DevProbe installed and the display asleep.
set -euo pipefail
target=${1:?panther serial}
log=${2:?new log}
pattern=${3:-strips}
level=${4:-179}
case "$pattern:$level" in
    strips:179|mask:179|edges:179|bias:179|rgb:179|rgb:30|rgb:7|mix:179|mix:30|mix:7) ;;
    *) exit 2 ;;
esac
test ! -e "$log"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
before=$(phone 'hidumper -s DisplayPowerManagerService')
grep -q 'Auto Adjust Brightness: OFF' <<<"$before"
grep -q 'Display Id=0 State=0 .* Brightness=179$' <<<"$before"
if grep -q OverrideBrightness <<<"$before"; then exit 1; fi
phone "hidumper -s PowerManagerService -a '-s'" | grep -q 'ScreenOffTime: Timeout=30000ms'
phone 'set -e
level='"$level"'
cleanup() {
    set +e
    if test "$level" != 179; then
        power-shell display -r
        sleep 2
    fi
    aa force-stop org.panther.devprobe || true
    power-shell timeout -r
    power-shell suspend
    sleep 1
    hidumper -s DisplayPowerManagerService
}
trap cleanup EXIT
cat /proc/sys/kernel/random/boot_id
power-shell timeout -o 90000
power-shell wakeup
sleep 1
if test "$level" != 179; then
    power-shell display -o "$level"
    sleep 1
fi
aa start -b org.panther.devprobe -a EntryAbility --ps probe '"$pattern"' --ps level "$level"

sleep 1
p=$(pidof org.panther.devprobe)
test -n "$p"
echo pid=$p
i=0
while test "$i" -lt 20; do
    test "$(pidof org.panther.devprobe)" = "$p"
    echo panel=$(cat /sys/class/backlight/panel0-backlight/actual_brightness)
    sleep 2.5
    i=$((i+1))
done
hilog -x -P "$p" -T DevProbe |grep -E "opt |load status"' >"$log"
phone "hidumper -s PowerManagerService -a '-s'" | grep -q 'ScreenOffTime: Timeout=30000ms'
grep -q 'Display Id=0 State=0 .* Brightness=179$' "$log"
grep -q 'Auto Adjust Brightness: OFF' "$log"
grep -q "opt pattern $pattern" "$log"
grep -q 'opt stop 20' "$log"
grep -qx 'DeviceBrightness=179' "$log"
