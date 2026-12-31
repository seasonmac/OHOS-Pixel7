set -eu
cat /proc/sys/kernel/random/boot_id
aa force-stop org.panther.devprobe
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe --ps probe video
sleep 2
p=$(pidof org.panther.devprobe)
echo pid=$p
test -n "$p" || exit 1
focus() {
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 ')
    id=$(echo "$w"|grep -E "^devprobe0 +0 +$p " |sed -E 's/^devprobe0 +0 +[0-9]+ +([0-9]+) .*/\1/')
    test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
}
for n in 1 2 3; do
    focus
    echo capture=$n
    grep VmRSS /proc/$p/status
    grep 'MFC-0$' /proc/interrupts
    grep 'DEC Normal' /sys/kernel/debug/mfc/mfc_info || true
    hidumper -s DisplayManagerService -a '-d 0'|grep -E 'Rotation:|DisplayRect:'
    if [ "$n" != 1 ]; then
        ./edge || ./edge || ./edge
    fi
    shot=$(snapshot_display -f "$PWD/$n.jpeg")
    echo "$shot" |grep '^process: display'
    echo "$shot" |grep '^success:'
    focus
    sleep 5
done
hilog -x -P "$p" -T DevIJK,SecondaryRender,DevProbe
hilog -x -P "$p" |grep "LocalIJK position=" || true
echo DONE
