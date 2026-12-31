# Temporary CP2A binding only. Never open fth_fd.
set -eu
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
path=/sys/bus/platform/devices/odm:fps_touch_handler
absent() {
    test ! -d /sys/module/fps_touch_handler
    test ! -d /sys/module/goog_touch_interface
    test ! -e /dev/fth_fd
    test ! -L "$path/driver"
}
absent
grep -Fx 'of:Nfps_touch_handlerT(null)Cgoogle,fps-touch-handler' "$path/modalias"
test "$(cat /sys/class/backlight/panel0-backlight/local_hbm_mode)" = 0
for dep in heatmap systrace touch_offload touch_bus_negotiator gs_drm_connector exynos_drm panel_samsung_drv; do
    grep -q "^$dep .* Live " /proc/modules
done
sh paths-device.sh >before
grep -Fx fth_eligible=1 before
grep -Fx fth_bound=0 before
cleanup() {
    if test -d /sys/module/fps_touch_handler; then
        rmmod fps_touch_handler || { echo FTH_UNLOAD_FAILED; return 1; }
    fi
    rmmod goog_touch_interface || { echo GTI_UNLOAD_FAILED; return 1; }
    sleep 1
    absent
    sh paths-device.sh >after
    grep -Fx fth_eligible=1 after
    grep -Fx fth_bound=0 after
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    echo RESTORED
}
insmod ./goog_touch_interface.ko
trap cleanup EXIT
insmod ./fps_touch_handler.ko
sleep 1
test -L "$path/driver"
readlink "$path/driver"
sh paths-device.sh >during
grep -Fx fth_bound=1 during
test -c /dev/fth_fd
ls -l /dev/fth_fd
echo BOUND
