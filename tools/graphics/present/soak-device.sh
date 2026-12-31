# Sourced by scan.sh. No captures outside the focused test application.
soak() {
    local gpu=/sys/class/misc/mali0/device
    sleep 1
    for i in $(seq 1 72); do
        focus || exit 1
        test "$(pidof org.panther.devprobe)" = "$p"
        read t rest </proc/uptime
        temp=$(cat /sys/class/power_supply/battery/temp)
        echo sample "$i" "$t" "$temp" "$(cat "$gpu/total_gpu_mem")" "$(cat "$gpu/cur_freq")"
        test "$temp" -gt 0 && test "$temp" -lt 400 || exit 1
        grep -E '^(VmRSS|Threads):' /proc/$p/status
        ./scan
        log=$(hilog -x -P "$p" -T DevPresent)
        echo "$log"|grep 'DevPresent:' |tail -3
        if echo "$log"|grep -q 'presented=18000'; then return 0; fi
        if echo "$log"|grep -q 'failed line='; then exit 1; fi
        if test "$mode" = pilot && test "$i" = 2; then return 0; fi
        sleep 4.5
    done
    return 1
}
