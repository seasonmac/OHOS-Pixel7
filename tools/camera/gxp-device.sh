# Invoked only with a verified Janeiro instance and an active FW path trap.
gxp_platform=/sys/bus/platform/devices/25c00000.gxp
test "$(cat "$fwparam")" = "$original$root/fw,"
grep -qx 'OF_COMPATIBLE_0=google,gxp' "$gxp_platform/uevent"
test "$(cat /sys/module/janeiro/initstate)" = live
sha256sum ../gxp.ko | grep '^2c458465633861943b235105b615062e005dd1c83ee1b926672ea626b42e8328 '
sha256sum ../gxp_fw_core0 | grep '^2265b1026a2d8528bed8b8a7b8f4b1a0bc51b470ad72fcb7920e6b26c20b54a7 '
sha256sum ../gxp_fw_core1 | grep '^6b4e0f364cf7e621e4f57ea70a3d1b06abb14a5e9690f4d0e67447922175a16e '
sha256sum ../gxp_fw_core2 | grep '^57b7422f50054d4a9d9bccfadf3f45dc4872115b36d7a1bf63f41e388c272542 '
sha256sum ../gxp_fw_core3 | grep '^cdb5a64e567feb8e0c621a187239c3f3f5009fdcbbd256c01627c98d6ac6523e '
for core in 0 1 2 3; do
    test ! -e "/vendor/firmware/gxp_fw_core$core"
    mv "../gxp_fw_core$core" "$root/fw/"
done
if [ ! -e /sys/module/gxp ]; then
    test ! -e "$gxp_platform/driver"
    echo 'hwl GXP load attempted; reboot required for module cleanup'
    insmod ../gxp.ko
else
    test -n "$reuse"
    test "$(cat /proc/sys/kernel/random/boot_id)" = "$reuse"
fi
test "$(cat /sys/module/gxp/initstate)" = live
test "$(cat /sys/module/gxp/refcnt)" = 0
test "$(cat /sys/module/gxp/scmversion)" = gc6f54e316c0b
sha256sum /sys/module/gxp/notes/.note.gnu.build-id | grep '^329d5415a235b6f3ba2a8fca1941808b792b4f7e0e4c54333ea6550efd752178 '
test "$(readlink -f "$gxp_platform/driver/module")" = /sys/module/gxp
test -e /sys/class/gxp/gxp/dev
echo "hwl GXP bound"
