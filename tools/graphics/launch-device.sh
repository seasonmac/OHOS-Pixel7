#!/system/bin/sh
# Only for the installed default or standalone BLE DevProbe. Does not tap or request access.
set -eu
param get ohos.boot.hardware | grep -Eq '^panther *$'
hidumper -s PowerManagerService -a '-s' |grep -q 'Current State: SLEEP'
foundation=$(pidof foundation)
rs=$(pidof render_service)
test -n "$foundation" && test -n "$rs" || exit 1
cat /proc/sys/kernel/random/boot_id
pkg=org.panther.devprobe
cleanup() {
    aa force-stop "$pkg"
    power-shell timeout -r
    power-shell suspend
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
stamp() { date "+$1 %m-%d %T.%3N"; }
focus() {
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E '^devprobe0 |^Focus window:|^EntryView ')
    id=$(echo "$w"|sed -nE "s/^$1 +0 +$2 +([0-9]+) .*/\1/p")
    test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
}
launch() {
    stamp BEGIN
    aa start -a EntryAbility -b "$pkg" -W
    stamp RETURN
    sleep 1
    p=$(pidof "$pkg")
    test -n "$p"
    focus devprobe0 "$p"
    echo FOCUS "$p" "$id" $(grep '^VmRSS:' "/proc/$p/status")
    echo PANEL $(cat /sys/class/backlight/panel0-backlight/brightness /sys/class/drm/card0-DSI-1/panel/refresh_rate)
}
power-shell wakeup
power-shell timeout -o 90000
for n in 1 2 3 4 5; do
    echo ROUND "$n"
    aa force-stop "$pkg"
    aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher |grep -q 'start ability successfully'
    sleep 1
    test -z "$(pidof "$pkg" || true)"
    focus EntryView "$(pidof com.ohos.launcher)"
    launch
    cold=$p
    window=$id
    hilog -x -P "$p" |grep -E 'DevProbe: (load status=|page ready|BLE initial permission=)|ArkUi flush first frame messages' |tail -3
    hilog -x -P "$foundation" -T WMSStartupPage |grep -E "FirstFrameCallback come, id: $id$"|tail -1
    aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher |grep -q 'start ability successfully'
    sleep 1
    focus EntryView "$(pidof com.ohos.launcher)"
    launch
    test "$p" = "$cold" && test "$id" = "$window" || exit 1
    test "$(pidof foundation)" = "$foundation"
    test "$(pidof render_service)" = "$rs"
done
cat /proc/sys/kernel/random/boot_id
echo DONE
