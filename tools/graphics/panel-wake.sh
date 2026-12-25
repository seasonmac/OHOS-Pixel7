# Run on panther via hdc shell, after panel-device.sh has been sourced.
set -eu
p=/sys/class/drm/card0-DSI-1/panel
d=/sys/kernel/debug/dri/0/crtc-0
test "$(cat "$p/panel_name")" = sdc-s6e3fc3-p10
test "$(cat "$p/op_hz")" = 90
test "$(cat "$p/refresh_rate")" = 90
test "$(cat "$p/power_state")" = Off
power-shell dump -a |grep 'Current State: SLEEP'
cat /proc/sys/kernel/random/boot_id
cat "$p/panel_extinfo" /sys/kernel/debug/dri/0/DSI-1/panel/rev
trap 'panel_close; power-shell suspend' EXIT
panel_open
echo 1 > "$tracepath/tracing_on"
power-shell wakeup
sleep 2
echo 0 > "$tracepath/tracing_on"
grep -E '^# entries-in-buffer|: (dsi_tx|dsi_cmd_fifo_status|irq_handler_entry):' "$tracepath/trace"
cat "$p/power_state" "$p/refresh_rate" "$p/op_hz"
echo ERRORS $(cat "$p/error_count_te" "$p/error_count_unknown")
