# Sourced into the HWL shell. Never hot-unload the thermal callback owner.
fwparam=/sys/module/firmware_class/parameters/path
platform=/sys/bus/platform/devices/1ce00000.janeiro
grep -qx 'OF_COMPATIBLE_0=google,darwinn' "$platform/uevent"
for driver in gsa gs_thermal cmupmucal exynos_pm_qos bts google_bcl; do
    test "$(cat "/sys/module/$driver/initstate")" = live
done
sha256sum /vendor/modules/google_bcl.ko | grep '^e8424f19f91f7235b66f05e34cb24d63e8b7b6f0b450a84cb517b8fdbd439601 '
sha256sum /vendor/modules/gs_thermal.ko | grep '^da55324aa4c0ef5807ebc60aed08d0317ac82f6351649da2d7fef61b5f5d9c39 '
sha256sum ../janeiro.ko | grep '^00d8df14f3b2f516fdf572b0b3ed956dd3e18dd166b66cae134d2d443e3d90a0 '
sha256sum ../edgetpu-janeiro.fw | grep '^52c1cccdf0e243d12fbc9f3b3911fe9c780a11d9a5bfda61744c7c3fdaded7c3 '
test ! -e /vendor/firmware/google/edgetpu-janeiro.fw
test -w "$fwparam"
original=$(cat "$fwparam")
test "$original" = '/vendor/firmware,'
verify_janeiro() {
    test "$(cat /sys/module/janeiro/initstate)" = live
    if [ -f ../gxp-device.sh ] && [ -e /sys/module/gxp ]; then
        test -L /sys/module/janeiro/holders/gxp
        test "$(cat /sys/module/janeiro/refcnt)" = 1
    else
        test "$(cat /sys/module/janeiro/refcnt)" = 0
    fi
    test "$(cat /sys/module/janeiro/srcversion)" = 7329A37AE2188BA29A8CB30
    test "$(cat /sys/module/janeiro/scmversion)" = g2d7eb4e9a518
    test "$(cat /sys/module/janeiro/version)" = 1.0
    sha256sum /sys/module/janeiro/notes/.note.gnu.build-id | grep '^673fd2634d3c7209eda9164cff5aeccccfea804a0a5f4f24714ce7370d3c3830 '
    test "$(readlink -f "$platform/driver/module")" = /sys/module/janeiro
    test -e /sys/class/edgetpu/janeiro/dev
}
if [ -n "$reuse" ]; then
    test "$(cat /proc/sys/kernel/random/boot_id)" = "$reuse"
    verify_janeiro
    echo "hwl Janeiro verified reuse=$reuse"
else
    test ! -e /sys/module/janeiro
    test ! -e "$platform/driver"
fi
root=$(cd .. && pwd)
mkdir -p "$root/fw/google"
mv ../edgetpu-janeiro.fw "$root/fw/google/"
# The kernel's comma-separated parameter requires the trailing comma to
# clear the second slot when restoring the original single directory.
restore_fw() {
    printf '%s' "$original" > "$fwparam" || return 1
    test "$(cat "$fwparam")" = "$original" || return 1
    echo "hwl firmware path restored"
}
trap 'restore_fw || echo "firmware path restore failed"' EXIT
trap 'exit 90' HUP INT TERM
printf '%s%s' "$original" "$root/fw" > "$fwparam"
test "$(cat "$fwparam")" = "$original$root/fw,"
if [ -z "$reuse" ]; then
    echo 'hwl Janeiro load attempted; reboot required for module cleanup'
    insmod ../janeiro.ko
fi
verify_janeiro
echo "hwl Janeiro bound"
