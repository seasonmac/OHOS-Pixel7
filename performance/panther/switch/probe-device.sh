set -eu
focus() {
    windows=$(hidumper -s WindowManagerService -a "-a" | grep -E "EntryView |devprobe0 |Focus window:")
    id=$(echo "$windows" | sed -nE "s/^$1 +0 +[0-9]+ +([0-9]+) .*/\\1/p")
    test -n "$id"
    echo "$windows" |grep -Eq "^Focus window: $id *$"
    echo FOCUS "$1" "$id"
}
param get ohos.boot.hardware | grep -Eq "^panther *$"
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe | grep -F "start ability successfully"
sleep 1
focus devprobe0
uitest uiInput click 540 1667
sleep 1
hilog -x -T DevProbe |grep " $(pidof org.panther.devprobe) .*tap="|tail -1
aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher | grep -F "start ability successfully"
sleep 2
focus EntryView
hidumper -s RenderService -a "fpsClear composer"
echo
for i in 1 2 3 4; do
    cat /proc/uptime
    aa start -a EntryAbility -b org.panther.devprobe | grep -F "start ability successfully"
    sleep 2
    focus devprobe0
    cat /proc/uptime
    aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher | grep -F "start ability successfully"
    sleep 2
    focus EntryView
done
hidumper -s RenderService -a "fps composer"
echo
echo DONE
