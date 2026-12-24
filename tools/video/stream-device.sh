set -eu
cat /proc/sys/kernel/random/boot_id
power-shell dump -a |grep 'Current State: SLEEP'
grep 'num_inst: 0,' /sys/kernel/debug/mfc/mfc_info
./cut ${mode:-} >events &
server=$!
cleanup() {
    kill "$server" 2>/dev/null || true
    wait "$server" || true
    cat events
    aa force-stop org.panther.devprobe
    power-shell suspend
}
trap cleanup EXIT
sleep 0.3
grep '^ready ' events
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe
sleep 2
p=$(pidof org.panther.devprobe)
echo pid=$p
for i in 1 2 3 4 5 6; do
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
    sleep 4
done
hilog -x -P "$p" |grep -E 'LocalIJK (position|state)=|OES swap=|OMX.Exynos.AVC.Decoder SetSurface|GPU=Mali-G710' |tail -55
echo DONE
