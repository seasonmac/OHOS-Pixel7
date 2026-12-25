# Existing driver interfaces only. No debugfs panel register transactions.
set -eu
p=/sys/class/drm/card0-DSI-1/panel
d=/sys/kernel/debug/dri/0/crtc-0
test "$(cat "$p/panel_name")" = sdc-s6e3fc3-p10
test "$(cat "$p/power_state")" = Off
test "$(cat "$p/op_hz")" = 90
test "$(cat "$p/refresh_rate")" = 90
test "$(cat "$d/force_te_on")" = 0
power-shell dump -a |grep 'Current State: SLEEP'
cat /proc/sys/kernel/random/boot_id
chmod 700 "$dir/mode"
restore_hs() {
    set +e
    panel_close
    if test "$(cat "$p/op_hz")" != 90; then echo 90 > "$p/op_hz"; fi
    if test "$(cat "$p/refresh_rate")" != 90; then "$dir/mode" 90; sleep 1; fi
    power-shell suspend
    sleep 1
    echo RESTORED $(cat "$p/refresh_rate" "$p/op_hz" "$p/power_state")
    cat /proc/sys/kernel/random/boot_id
}
trap restore_hs EXIT
power-shell wakeup
sleep 2
test "$(cat "$p/power_state")" = On
panel_open
echo 1 > "$tracepath/tracing_on"
echo BASE90 > "$tracepath/trace_marker"
sleep 1
"$dir/mode" 60
sleep 1
test "$(cat "$p/refresh_rate")" = 60
echo NS60 > "$tracepath/trace_marker"
echo 60 > "$p/op_hz"
test "$(cat "$p/op_hz")" = 60
sleep 1
echo TO90 > "$tracepath/trace_marker"
"$dir/mode" 90
# SetScreenActiveMode acknowledges the request before the DRM commit.
tries=0
while test "$(cat "$p/refresh_rate")" != 90; do
    tries=$((tries+1))
    test "$tries" -lt 25
    sleep 0.01
done
echo HS90 > "$tracepath/trace_marker"
echo 90 > "$p/op_hz"
test "$(cat "$p/op_hz")" = 90
sleep 2
echo 0 > "$tracepath/tracing_on"
grep -E '^# entries-in-buffer|: (tracing_mark_write|dsi_tx|dsi_cmd_fifo_status|irq_handler_entry):' "$tracepath/trace"
echo ERRORS $(cat "$p/error_count_te" "$p/error_count_unknown")
hidumper -s RenderService -a screen |grep activeMode
if test "${motion:-0}" = 1; then
    aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher
    sleep 1
    launcher=$(pidof com.ohos.launcher)
    focus() {
        test "$(pidof com.ohos.launcher)" = "$launcher"
        w=$(hidumper -s WindowManagerService -a '-a' |grep -E '^EntryView |^Focus window:')
        id=$(echo "$w" |sed -nE "s/^EntryView +0 +$launcher +([0-9]+) .*/\\1/p")
        test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
    }
    for x in 850 200 850 200; do
        focus
        test "$(cat "$p/refresh_rate")" = 90
        read now rest < /proc/uptime
        echo MOTION "$now" "$x"
        uitest uiInput swipe "$x" 1250 "$((1050-x))" 1250 1200 &
        sw=$!
        for i in 1 2 3 4 5 6; do
            sleep 0.2
            sed -nE 's/^< +([0-9]+[.][0-9]{6})> +(TE_INTERRUPT|DECON_FRAMEDONE).*/EDGE \1 \2/p' "$d/event" |tail -120
        done
        wait "$sw"
        focus
        echo MOTION_END
    done
    echo POST $(cat "$p/refresh_rate" "$p/op_hz" "$d/underrun_cnt" "$d/ecc_cnt" "$d/idma_err_cnt")
fi
