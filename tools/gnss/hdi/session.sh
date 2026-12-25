# Runs only in the private mount and network namespaces of check-overlay.
set -eu
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)"
test "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)"
entry=/vendor/bin/panther_gnss/receiver
test "$entry" -ef ./receiver
test ! -e /data/local/tmp/panther-gnss-session
test "$(cat /sys/bus/spi/devices/spi5.0/nstandby)" = 0
test "$(cat /sys/module/bcm47765/refcnt)" = 0
test -z "$(pidof gpsd lhd scd || true)"
echo "5269a59536ea8f5021de3946cdd694869473d8272cdea768bc95fc3244896c5f  /vendor/lib64/liblocation_gnss_stub_2.0.z.so" | sha256sum -cs
sh "$entry" check
case "$1" in
    binder-check) exec ./check-overlay binder-check ;;
    binder-session|binder-death|binder-stale|session) ;;
    *) exit 2 ;;
esac
timeout -k 5 115 sh "$entry" serve >broker.log 2>&1 &
pid=$!
for i in 1 2 3 4 5; do
    grep -qx receiver_broker=armed broker.log && break
    sleep 1
done
client=99
if grep -qx receiver_broker=armed broker.log; then
    client=0
    if test "$1" = session; then
        LD_LIBRARY_PATH=$PWD ./gnss-hdi session || client=$?
    else
        ./check-overlay "$1" || client=$?
    fi
fi
broker=0
wait "$pid" || broker=$?
grep -E '^(receiver_broker=armed|released=(LHD|GPSD|SUPL)|ISOLATED|STOPPED|RESTORED|client_exit=[0-9]+|BUSY|GPS_START|GPS_STOP|GPS_CLEANUP|ril_local_[a-z]+)$' broker.log || true
echo "session_exit=$client broker_exit=$broker"
test "$client" = 0 && test "$broker" = 0 || exit 1
test ! -e /data/local/tmp/panther-gnss-session
grep -qx RESTORED broker.log
