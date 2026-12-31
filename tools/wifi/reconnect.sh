#!/system/bin/sh
# Run in the private directory containing the three verified helper binaries.
set -eu
stamp() {
    read up rest < /proc/uptime
    echo "$up $*"
}
up_link() {
    test "$(cat /sys/class/net/wlan0/operstate 2>/dev/null)" = up
}
gateway_ok() {
    gw=$(./resolve --wlan-gateway) || return 1
    case "$gw" in ''|*[!0-9.]*) return 1;; esac
    ping -I wlan0 -c 1 -W 1 "$gw" 2>&1 |grep -q 'bytes from'
}
restore() {
    if test "$(./station state)" != active=1; then ./station enable || echo restore_failed; fi
    if test -n "${monitor:-}"; then
        kill "$monitor" 2>/dev/null || true
        wait "$monitor" || true
    fi
    cat "$events"
    unlink "$events"
}
param get ohos.boot.hardware |grep -q '^panther'
test "$(./station state)" = active=1
up_link
gateway_ok
initial=$gw
./connect
manager=$(pidof wifi_manager_service)
test -n "$manager"
events=$(mktemp ./monitor.XXXXXX)
trap restore EXIT
trap 'exit 1' HUP INT TERM
./station monitor > "$events" &
monitor=$!
for i in $(seq 1 30); do
    if grep -q ' associated$' "$events"; then break; fi
    sleep 0.1
done
grep -q ' associated$' "$events"
stamp baseline
./station disable
for i in $(seq 1 80); do
    if ! up_link && test "$(./station state)" = active=0; then break; fi
    sleep 0.25
done
if up_link || test "$(./station state)" != active=0; then exit 2; fi
stamp down
sleep 3
stamp enable_request
./station enable
for i in $(seq 1 180); do
    if up_link; then break; fi
    sleep 0.25
done
up_link || exit 3
stamp interface_up
read start rest < /proc/uptime
found=0
while :; do
    read now rest < /proc/uptime
    test $((${now%.*} - ${start%.*})) -lt 45 || exit 4
    if test "$found" = 0 && ./resolve --wlan-gateway | grep -q '^[0-9]'; then
        stamp route
        found=1
    fi
    if gateway_ok; then
        stamp gateway
        if test "$gw" = "$initial"; then echo same_gateway; else echo changed_gateway; fi
        for j in $(seq 1 6); do
            if ./connect; then
                stamp connected
                test "$(pidof wifi_manager_service)" = "$manager"
                test "$(./station state)" = active=1
                wait "$monitor"
                monitor=
                echo COMPLETE
                exit 0
            fi
            sleep 1
        done
        exit 5
    fi
    sleep 0.25
done
exit 4
