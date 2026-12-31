set -eu
param get ohos.boot.hardware | grep -Eq "^panther *$"
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe
sleep 1
pid=$(pidof org.panther.devprobe)
test -n "$pid"
windows=$(hidumper -s WindowManagerService -a "-a" |grep -E 'devprobe0 |Focus window:')
id=$(echo "$windows" | sed -nE "s/^devprobe0 +0 +$pid +([0-9]+) .*/\\1/p")
test -n "$id"
echo "$windows" |grep -Eq "^Focus window: $id *$"
pulse() { hilog -x -T DevProbe |grep " $pid .*pulse " |tail -2; }
before=$(pulse)
f=/sys/bus/i2c/devices/8-0043/default/vibe_state
test "$(cat "$f")" = 0
case "${mode:-pulse}" in
    pulse) x=540 ;;
    cancel) x=840 ;;
    *) exit 2 ;;
esac
uitest uiInput click "$x" 630 &
child=$!
last=-1
for i in $(seq 1 220); do
    read v <"$f"
    if test "$v" != "$last"; then
        read t rest < /proc/uptime
        echo state "$t" "$v"
        last=$v
    fi
    sleep 0.01
done
wait "$child"
test "$(pidof org.panther.devprobe)" = "$pid"
after=$(pulse)
test "$before" != "$after"
echo "$after"
echo DONE
