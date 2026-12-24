#!/system/bin/sh
# Read-only checks for bus01. No positioning, authentication or NFC commands.
set -eu
cat /proc/sys/kernel/random/boot_id
grep -Fx 'androidboot.slot_suffix = "_a"' /proc/bootconfig
param get bootevent.boot.completed |grep '^true'
pidof com.ohos.launcher
pidof render_service
grep -x up /sys/class/net/wlan0/operstate
sha256sum /vendor/etc/init/panther.cfg
for name in goodixfp bcm47765 st21nfc; do
    sha256sum "/vendor/modules/$name.ko"
    grep -x live "/sys/module/$name/initstate"
done
readlink /sys/bus/platform/devices/odm:goodixfp/driver |grep '/drivers/goodix_fp$'
readlink /sys/bus/spi/devices/spi5.0/driver |grep '/drivers/brcm gps spi$'
readlink /sys/bus/i2c/devices/8-0008/driver |grep '/drivers/st21nfc$'
for node in bbd_control bbd_patch bbd_sensor bbd_pwrstat ttyBCM goodix_fp st21nfc; do
    test -c "/dev/$node"
    ls -l "/dev/$node"
done
echo BOUND
