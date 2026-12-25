# Run in hdc shell on a sleeping test device. No screen or touch data collected.
set -eu
param get ohos.boot.hardware |grep -Eq '^panther *$'
d=/sys/kernel/debug/dri/0/crtc-0
p=/sys/class/drm/card0-DSI-1/panel
test -r "$d/event"
cat /proc/sys/kernel/random/boot_id
echo PIPELINE_V1
rs=$(pidof render_service)
power-shell dump -a |grep 'Current State: SLEEP'
test "$(cat "$p/refresh_rate")" = 90
changed=''
raised=0
check_sender() {
    local task=/proc/$rs/task/$sender
    grep -qx CompThread_0 "$task/comm" &&
        grep -Eq '^policy +: +0$' "$task/sched" &&
        grep -Eq "^prio +: +$1$" "$task/sched"
}
restore_affinity() {
    local failed=0
    for tid in $changed; do
        if test -d "/proc/$host/task/$tid"; then
            taskset -p ff "$tid" >/dev/null || failed=1
            taskset -p "$tid" |grep -q 'mask: ff$' || failed=1
        else
            failed=1
        fi
    done
    test "$failed" = 0 && echo AFFINITY_RESTORED
}
restore() {
    set +e
    if test "${nice_ab:-0}" = 1 && test -n "${sender:-}"; then
        if test "$raised" = 1 && check_sender 115; then
            renice -n 5 -p "$sender"
        fi
        check_sender 120 && echo NICE_RESTORED
    fi
    if test -n "$changed"; then restore_affinity; fi
    if test "${trace:-0}" != 0; then traceclose; fi
    if test "$(cat "$p/refresh_rate")" != 90; then
        "$dir/mode" 90
        sleep 1
    fi
    echo RESTORED "$(cat "$p/refresh_rate")"
    power-shell suspend
}
trap restore EXIT
if test "${trace:-0}" != 0; then traceinit; fi
if test "${nice_ab:-0}" = 1; then
    test "$hz" = 90 && test "$trace" = 3 && check_sender 120 || exit 1
    if test "$trial" = b90; then
        raised=1
        renice -n -5 -p "$sender"
        check_sender 115 || exit 1
        echo SENDER_NICE -5
    else
        echo SENDER_NICE 0
    fi
elif test "${trial:-}" = b90; then
    test "$hz" = 90 && test "$trace" = 2 || exit 1
    test "$(cat /sys/devices/system/cpu/online)" = 0-7
    for t in /proc/$host/task/*; do
        grep -q '^OS_IPC_' "$t/comm" || continue
        tid=${t##*/}
        taskset -p "$tid" |grep -q 'mask: ff$' || exit 1
        changed="$changed $tid"
        taskset -p f0 "$tid" >/dev/null
        taskset -p "$tid" |grep -q 'mask: f0$' || exit 1
    done
    test -n "$changed"
    echo AFFINITY_F0 "$changed"
fi
power-shell wakeup
aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher
sleep 1.5
if test "$hz" = 60; then
    "$dir/mode" 60
    sleep 1
fi
tries=0
until hidumper -s RenderService -a screen |grep -F "activeMode: 1080x2400, refreshRate=$hz"; do
    tries=$((tries+1))
    test "$tries" -lt 5 && test "$(pidof render_service)" = "$rs" || exit 1
    sleep 0.5
done
focus() {
 w=$(hidumper -s WindowManagerService -a '-a'|grep -E '^EntryView |^Focus window:')
 echo "$w"
 id=$(echo "$w"|sed -nE "s/^EntryView +0 +$(pidof com.ohos.launcher) +([0-9]+) .*/\1/p")
 test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
}
focus

pid=$(pidof com.ohos.launcher)
stamp() {
    read t rest < /proc/uptime
    echo "$1" "$t" "$(cat "$d/te_count")" "$(cat "$d/frame_done_count")" "$(cat "$p/refresh_rate")" "$(cat /sys/class/backlight/panel0-backlight/brightness)" "$(grep '^VmRSS:' /proc/$pid/status)"
}
for i in 1 2 3 4 5 6; do
    test "$(pidof com.ohos.launcher)" = "$pid"
    test "$(pidof render_service)" = "$rs"
    echo ROUND "$i" "$pid" "$rs"
    focus
    if test $((i%2)) = 1; then set -- 850 200; else set -- 200 850; fi
    if test "${trace:-0}" != 0; then tracebegin; fi
    stamp BEFORE
    uitest uiInput swipe "$1" 1250 "$2" 1250 1200 &
    sw=$!
    for n in 1 2 3 4 5 6; do
        sleep 0.20
        # Keep only event names, timestamps and TE counters. PREPARE_FB has
        # buffer identifiers in its payload, which must stay on the device.
        # Kernel timestamps are space-padded on freshly booted devices.
        sed -nE 's/^< +([0-9]+[.][0-9]{6}>)/< \1/
            /^< [0-9.]+> +TE_INTERRUPT/p
            s/^(< [0-9.]+> +)(PREPARE_FB|ATOMIC_COMMIT|ATOMIC_BEGIN|ATOMIC_FLUSH|DECON_FRAMESTART|DECON_FRAMEDONE|DSIM_FRAMEDONE).*/\1\2/p' \
            "$d/event" |tail -320
    done
    wait "$sw"
    stamp AFTER
    hidumper -s 10 -a 'composer fps' |grep -E '^[0-9]+$' |head -120
    if test "${trace:-0}" != 0; then traceend; fi
    focus
    sleep 0.3
done
for tid in $changed; do
    taskset -p "$tid" |grep -q 'mask: f0$' || exit 1
done
if test "$raised" = 1; then check_sender 115 || exit 1; fi
echo DONE
