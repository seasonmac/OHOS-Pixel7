set -eu
cat /proc/sys/kernel/random/boot_id
power-shell dump -a |grep 'Current State: SLEEP'
grep 'num_inst: 0,' /sys/kernel/debug/mfc/mfc_info
./cut ${mode:-} >events &
server=$!
cleanup() {
    if test "$mode" = --wlan || test "$mode" = --outage; then restore_wifi; fi
    kill "$server" 2>/dev/null || true
    wait "$server" || true
    cat events
    aa force-stop org.panther.devprobe
    power-shell suspend
}
trap cleanup EXIT
sleep 0.3
grep '^ready ' events
if test "$mode" = --wlan || test "$mode" = --outage; then check_wifi; fi
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe
sleep 2
p=$(pidof org.panther.devprobe)
echo pid=$p
if test "$mode" = --wlan || test "$mode" = --outage; then
    interrupt_wifi
    samples=7
    if test "$mode" = --outage; then samples=10; fi
elif test "$mode" = --seek; then
    samples=9
else
    samples=6
fi
for i in $(seq 1 "$samples"); do
    echo sample=$i
    cat /proc/uptime
    grep VmRSS /proc/$p/status
    grep 'MFC-0$' /proc/interrupts
    grep 'DEC Normal' /sys/kernel/debug/mfc/mfc_info || true
    hilog -x -P "$p" |grep 'LocalIJK position=' |tail -1
    if test "$i" -ge 2; then
        w=$(hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 ')
        id=$(echo "$w"|sed -nE "s/^devprobe0 +0 +$p +([0-9]+) .*/\1/p")
        test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
        ./edge || ./edge || echo edge_failed
    fi
    if test "$mode" = --wlan || test "$mode" = --outage; then sleep 3; else sleep 4; fi
done
if test "$mode" = --wlan || test "$mode" = --outage; then
    hilog -x -P "$p" |grep -E 'LocalIJK (info|clock)=' || true
fi
hilog -x -P "$p" |grep -E 'LocalIJK (position|state|seek)=|IjkPlayer onSeekComplete|OES swap=|OMX.Exynos.AVC.Decoder SetSurface|GPU=Mali-G710' |tail -55
echo DONE
