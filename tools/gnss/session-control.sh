set -eu
spi=/sys/bus/spi/devices/spi5.0
stats() {
    echo "standby_pin=$(cat "$spi/nstandby") request=$(cat "$spi/sspmcureq") refs=$(cat /sys/module/bcm47765/refcnt) messages=$(cat "$spi/statistics/messages") errors=$(cat "$spi/statistics/errors")"
}
idle() {
    if grep -q panther_gnss_ /sys/power/wake_lock; then return 1; fi
    test "$(cat "$spi/nstandby")" = 0
    test "$(cat "$spi/sspmcureq")" = 0
    test "$(cat /sys/module/bcm47765/refcnt)" = 0
    test -z "$(pidof lhd gpsd scd || true)"
}
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
stats
idle
cleanup() {
    if test -n "$(pidof lhd gpsd scd || true)" || test "$(cat /sys/module/bcm47765/refcnt)" != 0; then
        echo BUSY
        return 1
    fi
    if test "$(cat "$spi/nstandby")" = 1; then echo 0 >"$spi/nstandby"; fi
    sleep 1
    for i in $(seq 1 21); do
        grep -q panther_gnss_ /sys/power/wake_lock || break
        sleep 1
    done
    stats
    idle
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    echo RESTORED
}
trap cleanup EXIT
export outside=$(readlink /proc/self/ns/net)
export mountns=$(readlink /proc/self/ns/mnt)
test -n "$outside" && test -n "$mountns"
./runner
