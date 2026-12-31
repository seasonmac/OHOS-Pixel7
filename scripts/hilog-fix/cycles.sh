#!/system/bin/sh
# Run via HDC with the display unlocked or at the lock screen.
set -e
date
cat /proc/sys/kernel/random/boot_id /proc/uptime
param get bootevent.boot.completed
pidof render_service composer_host appspawn nwebspawn foundation faultloggerd distributeddata
power-shell wakeup
sleep 2
trap 'power-shell display -r' EXIT
for level in 48 160 96; do
    power-shell display -o "$level"
    sleep 1
    cat /sys/class/backlight/panel0-backlight/brightness /sys/class/backlight/panel0-backlight/actual_brightness
done
power-shell display -r
trap - EXIT
sleep 2
for n in 1 2 3; do
    power-shell suspend
    sleep 3
    power-shell dump -s | grep "Current State"
    power-shell wakeup
    sleep 3
    power-shell dump -s | grep "Current State"
    pidof render_service composer_host
done
cat /proc/uptime
