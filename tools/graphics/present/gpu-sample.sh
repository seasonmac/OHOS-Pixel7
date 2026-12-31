# Sourced in the device shell for a bounded panther trace. Do not change the
# maximum, the governor or thermal controls. The temporary floor only spans
# the post-launch or post-wake sample window.
(
set -eu
gpu=/sys/devices/platform/28000000.mali
mif=/sys/class/devfreq/17000010.devfreq_mif
for zone in /sys/class/thermal/thermal_zone*; do
    read sensor < "$zone/type"
    if test "$sensor" = G3D; then break; fi
done
test "$sensor" = G3D
read old < "$gpu/scaling_min_freq"
read cap < "$gpu/scaling_max_freq"
read temp < "$zone/temp"
test "$old" = 202000
test "$temp" -gt 0 && test "$temp" -lt 60000 || exit 1
restore_floor() {
    echo "$old" > "$gpu/scaling_min_freq"
    read actual < "$gpu/scaling_min_freq"
    test "$actual" = "$old" || exit 1
    echo RESTORED "$actual"
}
case "$floor" in
    202000) ;;
    400000)
        test "$cap" -ge "$floor"
        grep -qw "$floor" "$gpu/available_frequencies"
        trap restore_floor EXIT
        trap 'exit 1' HUP INT TERM
        echo "$floor" > "$gpu/scaling_min_freq"
        read actual < "$gpu/scaling_min_freq"
        test "$actual" = "$floor"
        ;;
    *) exit 1 ;;
esac
echo FLOOR "$floor"
n=0
while test "$n" -lt 36; do
    read t rest < /proc/uptime
    read f < "$gpu/cur_freq"
    read u < "$gpu/utilization"
    read m < "$mif/cur_freq"
    read temp < "$zone/temp"
    test "$temp" -gt 0 && test "$temp" -lt 60000 || exit 1
    echo SAMPLE "$t" "$f" "$u" "$m" "$temp"
    if test "${panel:-0}" = 1; then
        # Discard payloads, including addresses. Keep overlapping timestamp
        # windows so a missed collection is visible in the TE sequence.
        sed -nE 's/^< +([0-9]+[.][0-9]{6})> +TE_INTERRUPT[[:space:]]+te cnt\(([0-9]+)\).*/TE \1 \2/p
                 s/^< +([0-9]+[.][0-9]{6})> +(ATOMIC_FLUSH|DECON_FRAMESTART)[[:space:]]*$/\2 \1/p
                 s/^< +([0-9]+[.][0-9]{6})> +DECON_FRAMEDONE.*/DONE_US \1/p' \
            /sys/kernel/debug/dri/0/crtc-0/event |tail -200
    fi
    n=$((n+1))
    sleep 0.25
done
)
