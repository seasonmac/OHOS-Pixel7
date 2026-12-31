#!/system/bin/sh
# Observe the existing connection without toggling the radio.
set -eu
stamp() {
    read up rest < /proc/uptime
    echo "$up $*"
}
state() {
    hidumper -s PowerManagerService -a "-s" |grep -q "Current State: $1"
    stamp "$1"
}
probe() {
    gw=$(./resolve --wlan-gateway)
    case "$gw" in ''|*[!0-9.]*) exit 2;; esac
    test "$gw" = "$initial"
    ping -I wlan0 -c 1 -W 1 "$gw" 2>&1 |grep -q 'bytes from'
    stamp gateway
    ./connect
    stamp connected
}
param get ohos.boot.hardware | grep -Eq '^panther *$'
state SLEEP
manager=$(pidof wifi_manager_service)
test -n "$manager"
test "$(./station state)" = active=1
initial=$(./resolve --wlan-gateway)
probe
trap 'power-shell suspend' EXIT
trap 'exit 1' HUP INT TERM
for i in 1 2 3 4 5; do
    sleep 8
    state SLEEP
    stamp wake_request
    power-shell wakeup
    stamp wake_return
    ./connect
    stamp first_tcp
    probe
    state AWAKE
    test "$(pidof wifi_manager_service)" = "$manager"
    test "$(./station state)" = active=1
    power-shell suspend
    sleep 1
    state SLEEP
done
trap - EXIT
echo COMPLETE
