set -eu
clean() {
    aa force-stop org.panther.devprobe
    power-shell suspend
}
trap clean EXIT
cat /proc/sys/kernel/random/boot_id
power-shell wakeup
sleep 1
cat /sys/class/drm/card0-DSI-1/panel/refresh_rate
aa start -b org.panther.devprobe -a EntryAbility --ps probe present --ps pixelFormat "$format"
sleep 0.3
p=$(pidof org.panther.devprobe)
echo pid=$p
focus() {
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 ')
    id=$(echo "$w"|sed -nE "s/^devprobe0 +0 +$p +([0-9]+) .*/\1/p")
    test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$"
}
focus || { sleep 0.12; focus || exit 1; }
echo focused
if test "$mode" = short; then
    ./scan || { echo scan_error=$?; exit 1; }
else
    soak
fi
sleep 0.3
focus || { sleep 0.12; focus || exit 1; }
grep VmRSS /proc/$p/status
hilog -x -P "$p" -T DevPresent
echo DONE
