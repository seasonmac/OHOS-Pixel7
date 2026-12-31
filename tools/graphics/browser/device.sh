set -eu
pkg=com.ohos.browser
test -z "$(pidof "$pkg" || true)"
power-shell dump -a |grep -q 'Current State: SLEEP'
cat /proc/sys/kernel/random/boot_id
rs=$(pidof render_service)
./webgl >events &
server=$!
started=0
cleanup() {
    kill "$server" 2>/dev/null || true
    wait "$server" || true
    cat events
    if test "$started" = 1; then
        aa force-stop "$pkg"
        power-shell suspend
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
sleep 0.2
grep -q ready events
port=$(sed -nE 's/^port ([0-9]+)$/\1/p' events)
test -n "$port"
started=1
power-shell wakeup
sleep 1
stamp() { read up rest < /proc/uptime; echo "$1 $up"; }
focus() {
    test "$(pidof "$pkg")" = "$p" || exit 2
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E '^browser0 |^Focus window:')
    id=$(echo "$w"|sed -nE "s/^browser0 +0 +$p +([0-9]+) .*/\1/p")
    test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 2
    echo FOCUS "$p" "$id" $(grep '^VmRSS:' "/proc/$p/status")
}
sample() {
    for j in $(seq 1 80); do
        if grep -q "^sample [0-9]* $1," events; then break; fi
        if grep -q RESULT events; then break; fi
        sleep 0.1
    done
    grep -q "^sample [0-9]* $1," events || exit 3
    stamp complete
    focus
}
stamp cold
aa start -b "$pkg" -a MainAbility -A ohos.want.action.viewData -U "http://127.0.0.1:$port/start" -W
p=$(pidof "$pkg")
test -n "$p"
sample 0
aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher |grep 'start ability successfully'
sleep 2
w=$(hidumper -s WindowManagerService -a '-a'|grep -E '^EntryView |^Focus window:')
launcher=$(pidof com.ohos.launcher)
home=$(echo "$w"|sed -nE "s/^EntryView +0 +$launcher +([0-9]+) .*/\1/p")
test -n "$home" && echo "$w"|grep -Eq "^Focus window: $home *$" || exit 2
echo HOME
stamp home_return
aa start -b "$pkg" -a MainAbility -W
sample 1
power-shell suspend
sleep 2
power-shell dump -a |grep 'Current State: SLEEP'
stamp wake
power-shell wakeup
sleep 3
w=$(hidumper -s WindowManagerService -a '-a'|grep -E '^EntryView |^Focus window:|^browser0 |^ScreenLockWindow')
if echo "$w" |grep -Eq "^Focus window: $id *$"; then
    test "$1" != swipe || exit 2
    echo AUTO
else
    lock=$(echo "$w"|sed -nE 's/^ScreenLockWindow +0 +[0-9]+ +([0-9]+) .*/\1/p')
    if test -n "$lock" && echo "$w" |grep -Eq "^Focus window: $lock *$"; then echo WAKE_LOCK; fi
    if test "$1" = swipe; then
        test -n "$lock" && echo "$w" |grep -Eq "^Focus window: $lock *$" || exit 2
        stamp gesture
        uitest uiInput swipe 540 1900 540 550 1500 | grep -x 'No Error'
        echo SWIPE
    else
        echo RELAUNCH
        aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher
        sleep 1
        aa start -b "$pkg" -a MainAbility
    fi
fi
sample 2
sleep 0.3
grep -Eq '^RESULT PASS_MALI_WEBGL2_360_[0-9]+$' events
test "$(pidof render_service)" = "$rs"
trap - EXIT
cleanup
cat /proc/sys/kernel/random/boot_id
echo DONE
