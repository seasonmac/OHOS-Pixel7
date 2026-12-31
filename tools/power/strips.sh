#!/bin/bash
# Start only with the isolated DevProbe installed and the display asleep.
set -euo pipefail
target=${1:?panther serial}
log=${2:?new log}
pattern=${3:-strips}
level=${4:-179}
case "$pattern:$level" in
    strips:179|mask:179|edges:179|bias:179|rgb:179|rgb:30|rgb:7|mix:179|mix:30|mix:7|scene:179|scene:30|scene:7) ;;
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
dir=
if [[ $pattern == scene ]]; then
    bin=$(dirname "$log")/scene
    test -x "$bin"
    dir=$(phone 'mktemp -d /data/local/tmp/light.XXXXXXXX'|tr -d '\r')
    [[ $dir =~ ^/data/local/tmp/light\.[a-zA-Z0-9]{8}$ ]]
    trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
    hdc -t "$target" file send "$bin" "$dir/probe" >/dev/null
    phone "chmod 700 $dir/probe && sha256sum $dir/probe" |grep -F "$(shasum -a 256 "$bin"|cut -d' ' -f1)"
fi
phone 'set -e
dir='"$dir"'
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
if test -n "$dir"; then
    hilog -x -P "$p" -T DevProbe | grep -q "opt area 108 1080 2292" || exit 1
    focus() {
        test "$(pidof org.panther.devprobe)" = "$p" || return 1
        w=$(hidumper -s WindowManagerService -a "-a" |grep -E "Focus window:|^devprobe0 ")
        id=$(echo "$w"|sed -nE "s/^devprobe0 +0 +$p +([0-9]+) .*/\\1/p")
        test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$"
    }
    date "+anchor %s %m-%d %H:%M:%S"
    (
        start=$(date +%s)
        while test $(($(date +%s)-start)) -lt 49; do
            focus || exit 1
            "$dir/probe" || exit 1
            sleep 0.35
        done
    ) & job=$!
fi
i=0
while test "$i" -lt 20; do
    test "$(pidof org.panther.devprobe)" = "$p"
    echo panel=$(cat /sys/class/backlight/panel0-backlight/actual_brightness)
    sleep 2.5
    i=$((i+1))
done
if test -n "$dir"; then wait "$job"; fi
hilog -x -P "$p" -T DevProbe |grep -E "opt |load status"' >"$log"
phone "hidumper -s PowerManagerService -a '-s'" | grep -q 'ScreenOffTime: Timeout=30000ms'
grep -q 'Display Id=0 State=0 .* Brightness=179$' "$log"
grep -q 'Auto Adjust Brightness: OFF' "$log"
grep -q "opt pattern $pattern" "$log"
grep -q 'opt stop 20' "$log"
grep -qx 'DeviceBrightness=179' "$log"
