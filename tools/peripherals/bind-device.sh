set -eu
gps=/sys/bus/spi/devices/spi5.0
fp=/sys/bus/platform/devices/odm:goodixfp
test "$(cat "$gps/modalias")" = spi:bcm4775
test "$(cat "$fp/modalias")" = 'of:NgoodixfpT(null)Cgoodix,fingerprint'
test ! -e /sys/module/bcm47765
test ! -e /sys/module/goodixfp
test ! -L "$gps/driver"
test ! -L "$fp/driver"
cat /proc/sys/kernel/random/boot_id
for name in goodixfp bcm47765; do
    insmod "./$name.ko"
    sleep 1
    grep -x live /sys/module/$name/initstate
done
readlink "$fp/driver"
readlink "$gps/driver"
ls -l /dev |grep -Ei 'ttyBCM|bbd_|goodix|fingerprint|^.* gf_'
test -L "$fp/driver"
test -L "$gps/driver"
for node in bbd_control bbd_patch bbd_sensor bbd_pwrstat ttyBCM goodix_fp; do test -c "/dev/$node"; done
echo BOUND
