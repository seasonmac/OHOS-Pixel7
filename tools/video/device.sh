set -eu
p=$(pidof org.panther.devprobe)
codec=$(pidof av_codec_service)
test -n "$p" && test -n "$codec" || exit 1
echo pid=$p codec=$codec
cat /proc/sys/kernel/random/boot_id
focus() {
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 ')
    id=$(echo "$w" |grep -E "^devprobe0 +0 +$p " |sed -E 's/^devprobe0 +0 +[0-9]+ +([0-9]+) .*/\1/')
    test -n "$id" && echo "$w"|grep -qx "Focus window: $id" || exit 1
}
sample() {
    focus
    echo capture="$1"
    cat /proc/uptime
    grep VmRSS /proc/$p/status
    grep 'MFC-0$' /proc/interrupts
    grep 'DEC Normal' /sys/kernel/debug/mfc/mfc_info
    ls -l /proc/$codec/fd |grep /dev/video6
    hilog -x -P "$p" -T DevVideo | tail -1
    hilog -x -P "$codec" | grep 'PantherMFC decoded' |tail -1
    snapshot_display -f "$PWD/$1.jpeg" |grep 'success:'
    focus
}
for n in 1 2 3 4 5 6; do
    sample "$n"
    sleep 3.8
done
uitest uiInput keyEvent Home
sleep 3
hilog -x -P "$p" -T DevVideo|tail -3
aa start -b org.panther.devprobe -a EntryAbility --ps probe video
sleep 4
sample 7
hilog -x -P "$p" -T DevVideo|tail -45
echo DONE
