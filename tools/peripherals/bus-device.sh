set -eu
spi=/sys/bus/spi/devices/spi5.0
idle() {
    test "$(cat /sys/module/goodixfp/refcnt)" = 0
    test "$(cat /sys/module/bcm47765/refcnt)" = 0
    test "$(cat "$spi/nstandby")" = 0
    test "$(cat "$spi/sspmcureq")" = 0
    test "$(cat /sys/class/backlight/panel0-backlight/local_hbm_mode)" = 0
    echo IDLE $(cat "$spi/statistics/messages" "$spi/statistics/errors")
}
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
idle
for device in goodix bcm; do
    for i in 1 2 3; do
        ./probe "$device"
        sleep 0.25
        idle
    done
done
test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
echo COMPLETE
