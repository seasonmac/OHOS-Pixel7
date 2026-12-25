set -eu
p=/sys/devices/platform/bbd_pps
spi=/sys/bus/spi/devices/spi5.0
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
idle() {
    test ! -e /sys/module/bbd_pps_gpio
    test ! -L "$p/driver"
    test ! -e "$p/pps_assert"
    test "$(cat "$spi/nstandby")" = 0
    test "$(cat "$spi/sspmcureq")" = 0
    test "$(cat /sys/module/bcm47765/refcnt)" = 0
}
idle
grep -Fx 'of:Nbbd_ppsT(null)Cbbd-pps-gpio' "$p/modalias"
cleanup() {
    if test -d /sys/module/bbd_pps_gpio; then
        rmmod bbd_pps_gpio || { echo UNLOAD_FAILED; return 1; }
    fi
    idle
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    echo RESTORED
}
insmod ./bbd_pps_gpio.ko
trap cleanup EXIT
grep -x live /sys/module/bbd_pps_gpio/initstate
readlink "$p/driver" |grep '/drivers/bbd_pps_gpio$'
test -r "$p/pps_assert"
cat "$p/pps_assert"
sleep 1
cat "$p/pps_assert"
echo BOUND
