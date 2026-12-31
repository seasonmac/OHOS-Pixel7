# Only for the test DevProbe HAP on the 1080x2400 panther display at VPR 3.
set -eu
param get ohos.boot.hardware | grep -Eq '^panther *$'
power-shell wakeup
aa force-stop org.panther.devprobe
sleep 1
aa start -a EntryAbility -b org.panther.devprobe |grep 'start ability successfully'
sleep 2
pid=$(pidof org.panther.devprobe)
test -n "$pid"
echo PID "$pid"
check() {
    test "$(pidof org.panther.devprobe)" = "$pid"
    display=$(hidumper -s DisplayManagerService -a "-d 0")
    echo "$display"|grep -x "Rotation: $1"
    echo "$display"|grep -Fx "DisplayRect: [ 0, 0, $2, $3 ]"
    echo "$display"|grep -qx "VPR: 3"
    windows=$(hidumper -s WindowManagerService -a "-a"|grep -E 'devprobe0 |Focus window:')
    echo "$windows"
    id=$(echo "$windows"|sed -nE "s/^devprobe0 +0 +$pid +([0-9]+) .* +$2 +$3 +.*/\\1/p")
    test -n "$id"
    echo "$windows"|grep -Eq "^Focus window: $id *$"
}
logs() {
    hilog -x -T DevProbe |grep " $pid " |grep -E 'tap=|requested orientation|DevProbeGL|area |error'
    hilog -x -T ClientMsgHandler | grep " $pid .*Operation canceled" || true
}
shotdir=
cleanup() {
    if [ -n "$shotdir" ]; then
        rm -f "$shotdir/display.jpeg"
        rmdir "$shotdir"
    fi
    logs
}
trap cleanup EXIT
if [ "${CHECK_SCREENSHOT:-0}" = 1 ]; then
    shotdir=$(mktemp -d /data/local/tmp/rotation.XXXXXXXX)
    test -n "$shotdir"
fi
check 0 1080 2400
date "+WEB_BEGIN %m-%d %T.%3N"
uitest uiInput click 540 1265
sleep 3
for angle in 1 2 3 0; do
    case "$angle" in
        1|3) fromY=1265; w=2400; h=1080; x=1200; y=896 ;;
        2|0) fromY=740; w=1080; h=2400; x=540; y=1667 ;;
    esac
    uitest uiInput click 120 "$fromY"
    sleep 1.5
    check "$angle" "$w" "$h"
    if [ -n "$shotdir" ]; then
        shot=$(snapshot_display -f "$shotdir/display.jpeg")
        echo "$shot" |grep -E "^success: snapshot .*width: $w, height: $h$"
        rm -f "$shotdir/display.jpeg"
    fi
    uitest uiInput click "$x" "$y"
    sleep 0.6
done
aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher |grep 'start ability successfully'
sleep 2
desk=$(hidumper -s WindowManagerService -a "-a" |grep -E 'EntryView |Focus window:')
did=$(echo "$desk"|sed -nE 's/^EntryView +0 +[0-9]+ +([0-9]+) .*/\1/p')
test -n "$did"
echo "$desk"|grep -Eq "^Focus window: $did *$"
echo DESKTOP
aa start -a EntryAbility -b org.panther.devprobe |grep 'start ability successfully'
sleep 2
check 0 1080 2400
uitest uiInput click 540 1667
sleep 1
echo DONE
