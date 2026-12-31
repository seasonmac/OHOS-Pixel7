#!/system/bin/sh
# Use only the stock driver and governor. Never tune trip points or force min clocks.
set -eu
PATH=/system/bin:/bin:/vendor/bin
[ "$(uname -r)" = 6.1.162-android14-11-panther-ohos61 ] || exit 1
load() {
    [ -d /sys/module/$2 ] || insmod /vendor/modules/$1.ko
    test -d /sys/module/$2
}
load exynos-cpuhp exynos_cpuhp
load vh_thermal vh_thermal
load gs_thermal gs_thermal
for z in BIG MID LITTLE; do
    found=0
    for d in /sys/class/thermal/thermal_zone*; do
        [ "$(cat "$d/type")" = "$z" ] || continue
        [ "$(cat "$d/mode")" = enabled ] || exit 2
        t=$(cat "$d/temp")
        [ "$t" -gt 0 ] && [ "$t" -lt 77000 ] || exit 2
        test -r "$d/trip_point_0_temp" || exit 2
        found=1
        break
    done
    [ "$found" = 1 ] || exit 2
done
load exynos-acme exynos_acme
for p in 0 4 6; do
    test "$(cat /sys/devices/system/cpu/cpufreq/policy$p/scaling_governor)" = schedutil
done
