set -eu
p=/sys/class/drm/card0-DSI-1/panel
d=/sys/kernel/debug/dri/0/crtc-0
screen() { hidumper -s RenderService -a screen | grep -E 'supportedMode|activeMode'; }
test "$(cat "$p/refresh_rate")" = 90
modes=$(screen)
echo "$modes"
echo "$modes" | grep -Fq 'supportedMode[0]: 1080x2400, refreshRate=90'
echo "$modes" | grep -Fq 'supportedMode[1]: 1080x2400, refreshRate=60'
echo "$modes" | grep -Fq 'activeMode: 1080x2400, refreshRate=90'
chmod 700 "$dir/vsync" "$dir/mode"
power-shell wakeup
aa start -a EntryAbility -b org.panther.devprobe
sleep 2
pid=$(pidof org.panther.devprobe)
test -n "$pid"
restore() {
    if test "$(cat "$p/refresh_rate")" != 90 || test "$hz" = 60; then
        "$dir/mode" 90
        sleep 1
    fi
    echo restored $(cat "$p/refresh_rate")
    screen
}
trap restore EXIT
if test "$hz" = 60; then "$dir/mode" 60; sleep 1; fi
test "$(cat "$p/refresh_rate")" = "$hz"
screen
w=$(hidumper -s WindowManagerService -a "-a" |grep -E 'devprobe0|Focus window:')
echo "$w"
window=$(echo "$w"|sed -nE "s/.*devprobe0 +0 +$pid +([0-9]+) .*/\1/p")
test -n "$window"
echo "$w"|grep -Eq "Focus window: $window *$"
last_sweep() { hilog -x -T DevProbe |grep " $pid .*sweep" |tail -2; }
previous=$(last_sweep)
uitest uiInput click "$x" "$y"
sleep 1
"$dir/vsync" > "$dir/ticks" 2>&1 &
child=$!
for i in $(seq 1 21); do
    read up rest < /proc/uptime
    echo panel "$up" $(cat "$p/refresh_rate" "$d/te_count" "$d/frame_done_count" "$d/underrun_cnt" "$d/ecc_cnt" "$d/idma_err_cnt")
    sleep 1
done
rc=0
wait "$child" || rc=$?
cat "$dir/ticks"
echo vsync-rc=$rc
current=$(last_sweep)
test "$current" != "$previous"
echo "$current"
test "$(pidof org.panther.devprobe)" = "$pid"
echo DONE
