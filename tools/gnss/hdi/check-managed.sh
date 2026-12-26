#!/bin/sh
# Read-only, after boot and before a subscription. Never connects to the
# broker, opens a receiver node, or starts a system service.
set -eu
PATH=/system/bin:/bin
export PATH
proc=/proc
pkg=/vendor/bin/panther_gnss
fail() { echo "managed_error=$1"; exit 1; }

check_processes() {
    test "$(readlink "$proc/$broker/exe")" = "$pkg/broker" || fail executable
    test "$(cat "$proc/$host/comm")" = location_host || fail host
    grep -Eq '^Uid:[[:space:]]+0[[:space:]]+0[[:space:]]' "$proc/$broker/status" || fail broker_uid
    grep -Eq '^Uid:[[:space:]]+1022[[:space:]]+1022[[:space:]]' "$proc/$host/status" || fail host_uid
    caps=
    while read -r key value; do
        if test "$key" = CapEff:; then caps=$value; break; fi
    done <"$proc/$broker/status"
    case "$caps" in ''|*[!0-9a-fA-F]*) fail caps ;; esac
    # DAC_OVERRIDE, SYS_ADMIN, BLOCK_SUSPEND. Print the actual mask too.
    echo "broker_cap_eff=$caps"
    test "$((0x$caps & 0x1000200002))" = "$((0x1000200002))" || fail caps
    test "$proc/$broker/ns/net" -ef "$proc/$host/ns/net" || fail host_netns
    test "$proc/$broker/ns/net" -ef "$proc/1/ns/net" || fail init_netns
    # Different mount namespaces are fine if the processes see the same
    # vendor files and writable work volume as init.
    for item in /vendor/lib64/vendorGnssAdapter.so /vendor/lib64/libgnss_interface_service_2.0.z.so; do
        test "$proc/$host/root$item" -ef "$item" || fail host_mount
    done
    for item in "$pkg/broker" /bin/sh /vendor/panther/linker64 /data/local/tmp /data/vendor; do
        test "$proc/$broker/root$item" -ef "$item" || fail broker_mount
    done
}

check_listener() {
    inode=
    while read -r num ref protocol flags type state id path; do
        test "$path" = @panther.gnss.receiver.v1 || continue
        # Linux /proc/net/unix: SO_ACCEPTCON, SOCK_SEQPACKET, SS_UNCONNECTED.
        test "$flags:$type:$state" = 00010000:0005:01 || continue
        case "$id" in ''|*[!0-9]*) fail listener_inode ;; esac
        test -z "$inode" || fail duplicate_listener
        inode=$id
    done <"$proc/$broker/net/unix"
    test -n "$inode" || fail listener
    for fd in "$proc/$broker/fd/"*; do
        if test "$(readlink "$fd")" = "socket:[$inode]"; then return 0; fi
    done
    fail listener_owner
}

# No target directory, PID or service control supplied by the caller.
test "$#" = 0 || fail arguments
test "$(id -u)" = 0 || fail uid
param get bootevent.boot.completed | grep -Eq '^true[[:space:]]*$' || fail boot
broker=$(pidof broker) || fail broker
host=$(pidof location_host) || fail location_host
case "$broker$host" in ''|*[!0-9]*) fail ambiguous_pid ;; esac
check_processes
check_listener
test -c /dev/ttyBCM && test -c /dev/bbd_control || fail driver
test -r /sys/devices/platform/bbd_pps/pps_assert || fail pps
for item in /sys/module/bcm47765/refcnt /sys/bus/spi/devices/spi5.0/nstandby /sys/bus/spi/devices/spi5.0/sspmcureq; do
    test "$(cat "$item")" = 0 || fail hardware_busy
done
test ! -e /data/local/tmp/panther-gnss-session || fail workspace
test -z "$(pidof lhd gpsd scd || true)" || fail daemon
locks=$(cat /sys/power/wake_lock) || fail wake_lock_access
case "$locks" in *panther_gnss_*) fail wake_lock ;; esac
cd "$pkg"
manifest=$(sha256sum SHA256SUMS) || fail manifest
case "${manifest%% *}" in
    a9a2de539be34c6f230c8ca3562f86e92f3f83d19e7b8205c8c723e4b4beb68b) echo broker_package=11 ;;
    734838eeaa4fd554c43ddffc8791498c70f99a56b17d5e1006a6fcb8dc4a9b42) echo broker_package=12 ;;
    *) fail manifest ;;
esac
sha256sum -cs SHA256SUMS || fail payload
echo "managed=verified broker=$broker host=$host idle=1"
