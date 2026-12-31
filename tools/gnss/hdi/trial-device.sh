# Explicit live GNSS trial. Only run after the host checks the package.
set -eu
umask 077
unset LD_PRELOAD LD_LIBRARY_PATH
export PATH=/system/bin:/bin
test "$#" = 1
case "$1" in check|twice|interval|expiry) ;; *) exit 2 ;; esac
adapter=/vendor/lib64/vendorGnssAdapter.so
service=/vendor/lib64/libgnss_interface_service_2.0.z.so
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
test "$(id -u)" = 0
test "$(uname -r)" = 6.1.162-android14-11-panther-ohos61
test "$(readlink /proc/self/ns/mnt)" = "$(readlink /proc/1/ns/mnt)"
test "$(readlink /proc/self/ns/net)" = "$(readlink /proc/1/ns/net)"
check_base() {
    sha256sum -cs <<'SUM' || return 1
ee2288ae8a97435d976f980c243f615607b856fe21c1d1c88b5c00184a5079b6  /vendor/lib64/vendorGnssAdapter.so
6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d  /vendor/lib64/libgnss_interface_service_2.0.z.so
64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814  /vendor/etc/init/hdf_devhost.cfg
SUM
    ! grep -F " $adapter " /proc/self/mountinfo || return 1
    ! grep -F " $service " /proc/self/mountinfo || return 1
}
idle() {
    test "$(cat /sys/bus/spi/devices/spi5.0/nstandby)" = 0 &&
    test "$(cat /sys/bus/spi/devices/spi5.0/sspmcureq)" = 0 &&
    test "$(cat /sys/module/bcm47765/refcnt)" = 0 &&
    test ! -e /data/local/tmp/panther-gnss-session &&
    test -z "$(pidof gpsd lhd scd || true)" &&
    ! grep -q panther_gnss_ /sys/power/wake_lock
}
host() {
    pid=$(pidof location_host) || return 1
    case "$pid" in ''|*[!0-9]*) return 1 ;; esac
    grep -Eq '^Uid:[[:space:]]+1022[[:space:]]' /proc/$pid/status &&
    test "$(readlink /proc/$pid/ns/net)" = "$(readlink /proc/self/ns/net)" &&
    test "/proc/$pid/ns/mnt" -ef /proc/self/fd/7 &&
    test "${want_a:-$adapter}" -ef "/proc/$pid/root$adapter" &&
    test "${want_s:-$service}" -ef "/proc/$pid/root$service"
}
halt_host() {
    service_control stop location_host || return 1
    for i in $(seq 1 10); do
        if ! pidof location_host >/dev/null; then return 0; fi
        sleep 1
    done
    return 1
}
start_host() {
    service_control start location_host || return 1
    for i in $(seq 1 12); do
        sleep 1
        if host && ./gnss-hdi remote-config; then
            echo "host_ready=$pid"
            return 0
        fi
    done
    return 1
}
check_base
idle
host
echo "original_host=$pid"
./gnss-hdi remote-config
a=0
s=0
listener=
restore() {
    rc=$?
    trap - EXIT HUP INT TERM
    set +e
    if test -n "$listener"; then
        kill -TERM "$listener" 2>/dev/null
        wait "$listener" || rc=1
        grep -E '^(receiver_broker=multi_armed|receiver_interval_ms=[0-9]+|STOPPED|RESTORED|client_exit=[0-9]+|GPS_START|ISOLATED|BUSY)$' broker.log
    fi
    if test "$a$s" != 00; then halt_host || rc=1; fi
    unset want_a want_s
    if test "$s" = 1; then
        ./arm release 1 || rc=1
    fi
    if test "$a" = 1; then
        ./arm release 0 || rc=1
    fi
    if (set -e; check_base) && start_host && idle && test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"; then
        echo system_restored=1
        rm -f running
    else
        echo system_restored=0
        rc=1
    fi
    exit "$rc"
}
touch running
trap restore EXIT
trap 'exit 1' HUP INT TERM
halt_host
./arm bind 0
a=1
./arm bind 1
s=1
want_a=./vendorGnssAdapter.so
want_s=./libgnss_interface_service_2.0.z.so
start_host
trial=$pid
for lib in "$want_a" "$want_s"; do
    inode=$(stat -c %i "$lib")
    grep -Eq " r-xp .* $inode +.*${lib##*/}$" /proc/$trial/maps
done
echo candidate_mapped=1
./gnss-hdi system-check
idle
if test "$1" = twice || test "$1" = interval || test "$1" = expiry; then
    ./arm >broker.log 2>&1 &
    listener=$!
    for i in 1 2 3 4 5; do
        grep -qx receiver_broker=multi_armed broker.log && break
        sleep 1
    done
    grep -qx receiver_broker=multi_armed broker.log
    for round in 1 2; do
        case "$1:$round" in
            expiry:1) ./gnss-hdi system-expiry ;;
            expiry:2) ./gnss-hdi system-short ;;
            interval:1) ./gnss-hdi system-interval ;;
            interval:2) ./gnss-hdi system-default ;;
            *) ./gnss-hdi system-session ;;
        esac
        idle
        test "$(pidof location_host)" = "$trial"
        kill -0 "$listener"
        echo "system_round=$round host=$trial broker=$listener"
    done
    test "$(grep -cx RESTORED broker.log)" = 2
fi
echo system_trial=1
