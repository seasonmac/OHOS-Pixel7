# Runs only with the DevProbe gesture test build in the default Panther configuration.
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
focus() {
    test "$(pidof org.panther.devprobe)" = "$pid"
    windows=$(hidumper -s WindowManagerService -a "-a" |grep -E "devprobe0 |Focus window:")
    id=$(echo "$windows" | sed -nE "s/^devprobe0 +0 +$pid +([0-9]+) .* +1080 +2400 +.*/\\1/p")
    test -n "$id"
    echo "$windows" |grep -Eq "^Focus window: $id *$"
}
report() {
    hilog -x -T DevProbe |grep " $pid .*DevProbe:" |grep -E 'pad |pinch |pan3 |error'
}
trap report EXIT
focus
hidumper -s DisplayManagerService -a "-d 0" |grep -x 'VPR: 3'
uitest uiInput click 540 940
sleep 1
report |grep -F 'pad area 360 x'
for i in 1 2 3; do
    focus
    uinput -T -m 400 1300 200 1300 680 1300 880 1300
    sleep 0.6
    uinput -T -m 200 1300 400 1300 880 1300 680 1300
    sleep 0.6
    uinput -T -m 240 1700 240 1000 540 1700 540 1000 840 1700 840 1000
    sleep 0.6
done
focus
echo DONE
