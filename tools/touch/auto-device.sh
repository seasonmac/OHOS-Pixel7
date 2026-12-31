# Keep the device upright in portrait. A physical turn is a separate test.
set -eu
param get ohos.boot.hardware |grep -Eq '^panther *$'
power-shell wakeup
aa force-stop org.panther.devprobe
sleep 1
aa start -a EntryAbility -b org.panther.devprobe |grep 'start ability successfully'
sleep 2
pid=$(pidof org.panther.devprobe)
test -n "$pid"
echo PID "$pid"
report() {
    hilog -x -T DevProbe |grep " $pid .*DevProbe:" |grep -E 'gravity |auto |pad area|requested orientation'
}
trap report EXIT
check() {
    test "$(pidof org.panther.devprobe)" = "$pid"
    win=$(hidumper -s WindowManagerService -a "-a" |grep -E "devprobe0 |Focus window:")
    id=$(echo "$win"|sed -nE "s/^devprobe0 +0 +$pid +([0-9]+) .* +$1 +$2 +.*/\\1/p")
    test -n "$id"
    echo "$win" |grep -Eq "^Focus window: $id *$"
    screen=$(hidumper -s DisplayManagerService -a "-s 0")
    echo "$screen"|grep -x "Rotation: $3"
    echo "$screen"|grep -qx "VPR: 3"
    if test "$#" = 4; then echo "$screen"|grep -x "Orientation: $4"; fi
}
channels() {
    hidumper -s SensorService -a "-o" |grep 'sensorType:GRAVITY'
}
check 1080 2400 0
channels
uitest uiInput click 120 1265
sleep 2
check 2400 1080 1 2
uitest uiInput click 1200 450
sleep 1
check 2400 1080 1 2
report |grep 'pad area 800 x'
uitest uiInput click 1050 245
sleep 4
check 1080 2400 0 5
channels
uitest uiInput click 410 222
sleep 1
check 1080 2400 0 1
channels
echo DONE
