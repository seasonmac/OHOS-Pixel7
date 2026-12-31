set -eu
d=/sys/bus/i2c/devices/8-0008
test "$(cat "$d/modalias")" = 'of:Nst21nfcT(null)Cst,st21nfc'
test "$(cat /sys/module/exynos_pmu_if/initstate)" = live
test ! -e /sys/module/st21nfc
test ! -L "$d/driver"
cat /proc/sys/kernel/random/boot_id
insmod ./st21nfc.ko
trap 'rmmod st21nfc' EXIT
sleep 1
grep -x live /sys/module/st21nfc/initstate
readlink "$d/driver" | grep "/drivers/st21nfc$"
test -c /dev/st21nfc
ls -l /dev/st21nfc
trap - EXIT
rmmod st21nfc
test ! -e /sys/module/st21nfc
test ! -L "$d/driver"
test ! -e /dev/st21nfc
echo released
