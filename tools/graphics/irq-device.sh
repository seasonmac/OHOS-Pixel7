set -eu
p=/sys/class/drm/card0-DSI-1/panel
d=/sys/kernel/debug/dri/0/crtc-0
param get ohos.boot.hardware | grep -Eq "^panther *$"
test "$(cat "$d/force_te_on")" = 0
test "$(cat "$p/refresh_rate")" = 90
screen() { hidumper -s RenderService -a screen | grep -E 'supportedMode|activeMode'; }
modes=$(screen)
echo "$modes" | grep -F 'supportedMode[0]: 1080x2400, refreshRate=90'
echo "$modes" | grep -F 'supportedMode[1]: 1080x2400, refreshRate=60'
echo "$modes" | grep -F 'activeMode: 1080x2400, refreshRate=90'
cat "$p/panel_name" /sys/kernel/debug/dri/0/DSI-1/panel/rev
cat /proc/sys/kernel/random/boot_id
chmod 700 "$dir/mode"
cycle=${cycle:-0}
if test "$cycle" = 1; then
    test "$(cat "$p/panel_name")" = sdc-s6e3fc3-p10
    test "$(cat "$p/op_hz")" = 90
    test -w "$p/op_hz"
fi
restore() {
    set +e
    if test "${panel:-0}" = 1; then panel_close; fi
    if test "$cycle" = 1 && test "$(cat "$p/op_hz")" != 90; then
        echo 90 > "$p/op_hz"
    fi
    if test "$(cat "$p/refresh_rate")" != 90; then
        "$dir/mode" 90
        sleep 1
    fi
    echo restored $(cat "$p/refresh_rate")
    screen
    if test "${panel:-0}" = 1; then power-shell suspend; fi
}
if test "${panel:-0}" = 1; then
    power-shell dump -a |grep 'Current State: SLEEP'
    test "$(cat "$p/panel_name")" = sdc-s6e3fc3-p10
    test "$(cat "$p/op_hz")" = 90
fi
trap restore EXIT
switch_mode() {
    if test "${panel:-0}" = 1; then panel_mode "$1"; else "$dir/mode" "$1"; fi
}
power-shell wakeup
sleep 2
if test "${panel:-0}" = 1; then panel_open; fi
switch_mode 60
sleep 1
test "$(cat "$p/refresh_rate")" = 60
sample() {
    read up rest < /proc/uptime
    read te < "$d/te_count"
    read done_count < "$d/frame_done_count"
    irq=$(grep ' exynos-crtc-0$' /proc/interrupts)
    echo SAMPLE "$up" "$te" "$done_count" "$irq"
}
for hz in 90 60 90; do
    if test "$(cat "$p/refresh_rate")" != "$hz"; then
        switch_mode "$hz"
        sleep 1
    fi
    screen | grep -F "activeMode: 1080x2400, refreshRate=$hz"
    test "$(cat "$p/refresh_rate")" = "$hz"
    if test "$cycle" = 1 && test "$hz" = 60; then
        for op in 60 90; do
            test "$(cat "$p/refresh_rate")" = 60
            echo "$op" > "$p/op_hz"
            sleep 0.5
            test "$(cat "$p/op_hz")" = "$op"
            echo OP "$op" at 60
        done
    fi
    echo BEGIN "$hz" $(cat "$p/op_hz" "$p/dsim/hs_clock")
    sample
    for i in 1 2; do sleep 1; sample; done
    test "$(cat "$p/refresh_rate")" = "$hz"
    echo END "$hz"
done
cat /proc/sys/kernel/random/boot_id
