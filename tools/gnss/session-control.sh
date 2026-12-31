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
    if grep -qw panther_gnss_session /sys/power/wake_lock; then
        echo panther_gnss_session >/sys/power/wake_unlock
    fi
    if test -n "$(pidof lhd gpsd scd || true)" || test "$(cat /sys/module/bcm47765/refcnt)" != 0; then
        echo BUSY
        return 1
    fi
    if test "$(cat "$spi/nstandby")" = 1; then echo 0 >"$spi/nstandby"; fi
    # Exclusive broker workdir, clean admission, daemons gone, device idle.
    # Release only our known timed locks. Leave unknown owners to expire.
    if test "${adapter:-0}" = 2 && test "$(cat "$spi/sspmcureq")" = 0; then
        for owner in LHD GPSD SUPL; do
            name=panther_gnss_$owner
            case " $(cat /sys/power/wake_lock) " in
                *" $name "*)
                    if echo "$name" >/sys/power/wake_unlock; then echo "released=$owner"; fi ;;
            esac
        done
    fi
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
test "$duration" -ge 1 && test "$duration" -le 60 || exit 2
echo "panther_gnss_session $((duration+25))000000000" >/sys/power/wake_lock
grep -qw panther_gnss_session /sys/power/wake_lock
export outside=$(readlink /proc/self/ns/net)
export mountns=$(readlink /proc/self/ns/mnt)
test -n "$outside" && test -n "$mountns"
./runner
