set -eu
state() {
    cat /proc/sys/kernel/random/boot_id
    pidof camera_service
    pidof render_service
}
grep -Eq '^androidboot\.hardware\.platform[[:space:]]*=[[:space:]]*"gs201"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.revision[[:space:]]*=[[:space:]]*"MP1[.]0"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.hardware[[:space:]]*=[[:space:]]*"panther"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.hw\.soc\.rev[[:space:]]*=[[:space:]]*"2"[[:space:]]*$' /proc/bootconfig
before=$(state)
echo "$before"
unset LD_PRELOAD
cd stage
sha256sum -cs SHA256SUMS
cd ..
if [ -f ../hwl-config.tar ]; then
    umask 022
    tar xf ../hwl-config.tar
    test -f apex/com.google.pixel.camera.hal/etc/lib64/camera/panther_fallback_map.binarypb
fi
mkdir -p vendor/panther
mv stage/*.so vendor/panther/
cp /vendor/panther/*.so vendor/panther/
if test -f ../offline-sensor.so; then
    cp ../offline-sensor.so vendor/panther/
fi
chmod 755 . vendor vendor/panther
chmod 644 vendor/panther/*.so
chmod 700 ../hwl
if [ -n "$mode" ]; then
    test -d /sys/module/lwis
    sha256sum /vendor/modules/lwis.ko | grep '^82ba03bfcef4a31aa2c13f2451f16962af79c784254cd856c02b952c985b7735 '
    test "$(ls -1 /sys/class/lwis | wc -l)" -eq 24
    test "$(ls -1 /dev/lwis-* | wc -l)" -eq 24
fi
rc=0
LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$PWD/../hwl" $mode 2>&1 &
probe=$!
sleep 2
if [ -r /proc/$probe/wchan ]; then
    for t in /proc/$probe/task/*; do
        echo "hwl wait $(cat "$t/comm" 2>/dev/null) $(cat "$t/wchan" 2>/dev/null)"
    done
fi
wait "$probe" || rc=$?
echo "hwl exit=$rc"
if [ -n "$mode" ]; then
    LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$PWD/../hwl" --check-lwis 2>&1
    test -z "$(ls -A dev)"
fi
test "$before" = "$(state)"
echo RESTORED
