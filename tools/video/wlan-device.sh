# Sourced by stream.sh in a fresh private test directory. No SSIDs or IPs logged.
stamp() {
    read up rest < /proc/uptime
    echo "$up $1"
}
gateway() {
    gw=$(./resolve --wlan-gateway) || return 1
    case "$gw" in ''|*[!0-9.]*) return 1;; esac
    ping -I wlan0 -c 1 -W 1 "$gw" 2>&1 |grep -q 'bytes from'
}
check_wifi() {
    chmod 700 station resolve
    test "$(./station state)" = active=1
    gateway
    manager=$(pidof wifi_manager_service)
    ./station monitor >monitor &
    watcher=$!
    sleep 0.3
    grep -q ' associated$' monitor
}
restore_wifi() {
    if test "${changed:-0}" = 1; then ./station enable || echo restore_failed; fi
    if test -n "${watcher:-}"; then
        kill "$watcher" 2>/dev/null || true
        wait "$watcher" || true
        cat monitor
    fi
}
interrupt_wifi() {
    for n in $(seq 1 60); do grep -qx pause events && break; sleep 0.1; done
    grep -qx pause events
    stamp disable
    changed=1
    ./station disable
    for n in $(seq 1 40); do
        if test "$(./station state)" = active=0 && test "$(cat /sys/class/net/wlan0/operstate 2>/dev/null)" != up; then
            touch down
            break
        fi
        sleep 0.2
    done
    test -f down
    stamp down
    sleep 1
    stamp enable
    ./station enable
    for n in $(seq 1 100); do
        if test "$(cat /sys/class/net/wlan0/operstate 2>/dev/null)" = up && gateway; then
            stamp gateway
            touch online
            changed=0
            break
        fi
        sleep 0.2
    done
    test -f online
    test "$(pidof wifi_manager_service)" = "$manager"
}
