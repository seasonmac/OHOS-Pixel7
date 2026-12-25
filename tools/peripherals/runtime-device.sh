set -eu
state() {
    cat /proc/sys/kernel/random/boot_id
    pidof camera_service
    pidof render_service
    cat /sys/bus/spi/devices/spi5.0/nstandby
    cat /sys/class/backlight/panel0-backlight/local_hbm_mode
}
before=$(state)
printf '%s\n' "$before"
test "$(cat /sys/bus/spi/devices/spi5.0/nstandby)" = 0
test "$(cat /sys/class/backlight/panel0-backlight/local_hbm_mode)" = 0
cd stage
sha256sum -cs SHA256SUMS
echo VERIFIED
unset LD_PRELOAD
for exe in lhd gpsd scd android.hardware.biometrics.fingerprint-service.goodix android.hardware.camera.provider@2.7-service-google; do
    echo "BEGIN $exe"
    rc=0
    LD_LIBRARY_PATH="$PWD:/vendor/panther" /vendor/panther/linker64 --list "$PWD/$exe" 2>&1 || rc=$?
    echo "END $exe $rc"
done
chmod 700 gps-table
for i in 1 2 3; do sh gps-table.sh; done
chmod 700 load-private
cd ..
mkdir -p vendor/panther
mv stage/*.so vendor/panther/
cp /vendor/panther/*.so vendor/panther/
chmod 755 . stage vendor vendor/panther
chmod 644 vendor/panther/*.so
for kind in goodix camera; do
    rc=0
    LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$PWD/stage/load-private" "$kind" 2>&1 || rc=$?
    echo "LOAD $kind $rc"
done
test "$before" = "$(state)"
echo RESTORED
