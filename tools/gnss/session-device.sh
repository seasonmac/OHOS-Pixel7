set -eu
test "$(readlink /proc/self/ns/net)" != "$outside"
test "$(readlink /proc/self/ns/mnt)" != "$mountns"
echo ISOLATED
echo session_seconds=$duration
unset LD_PRELOAD LD_LIBRARY_PATH
if test "$adapter" = 1; then
    test "$PWD/gps-client" -ef /vendor/bin/panther_gnss/gps-client || exit 5
    echo GNSS_ADAPTER=1
    chmod 700 . adapter-probe
    # Only the OHOS adapter may be looked up by SONAME in this process.
    # The private working directory also contains incompatible Bionic libs.
    mkdir -m 700 ohos-lib
    ln vendorGnssAdapter.so ohos-lib/vendorGnssAdapter.so
    # Resolve the vendor table before launching either hardware daemon.
    if ! timeout -k 1 3 env LD_LIBRARY_PATH="$PWD/ohos-lib" ./adapter-probe --check-loader >loader.log 2>&1; then
        cat loader.log
        echo loader_preflight_failed
        exit 10
    fi
fi
spi=/sys/bus/spi/devices/spi5.0
. ./receiver.sh
priority=LOG_ERROR
if test "$diag" = 1; then
    echo GNSS_DIAG=1
    priority=LOG_DEBUG
    phase=before
    receiver_snapshot
fi
sed -e "s|^LhePatch=.*|LhePatch=$PWD/SensorHub.patch|" \
    -e 's|^LogDirectory=.*|LogDirectory=/data/vendor/gps/|' \
    -e "s/^LogEnabled=false/LogEnabled=$([ "$diag" = 1 ] && echo true || echo false)/" \
    -e 's/^Log=JAVA/Log=LOGCAT/' lhd.conf >/vendor/etc/gnss/lhd.conf
sed -e 's/\(SuplEnable\|RtoEnable\|RtiEnable\|HttpSyncLto\|SuplUseApnNI\)="true"/\1="false"/g' \
    -e 's/LogEnabled="false"/LogEnabled="true"/;s/Log="JAVA"/Log="LOGCAT"/;' -e "s/LOG_INFO/$priority/" -e 's/LOG_NMEA | //;s|/sdcard/gps/broadcom/storage/|/data/vendor/gps/|' \
    -e 's/SensorsMask="0x244"/SensorsMask="0x0" RILEnabled="false" SensorsEnable="false" SensorsForceEnable="false"/' \
    -e 's|/sdcard/gps/broadcom/storage/|/data/vendor/gps/|' gps.xml >/vendor/etc/gnss/gps.xml
grep -q 'SuplEnable="false"' /vendor/etc/gnss/gps.xml
grep -q 'HttpSyncLto="false"' /vendor/etc/gnss/gps.xml
chmod 700 lhd gpsd gps-client
run() {
    name=$1
    limit=$2
    shift 2
    extra=
    if test "$name" = gpsd; then extra=":$PWD/offline.so"; fi
    export extra
    (rc=0; timeout -k 1 "$limit" sh -c 'echo $$ >"$1.pid"; exec env LD_LIBRARY_PATH="$PWD:/vendor/panther" LD_PRELOAD="$PWD/session-events.so$extra" /vendor/panther/linker64 "$PWD/$@"' sh "$name" "$@" || rc=$?
    echo "daemon_exit_$name=$rc") 2>&1 |
        grep -oE '^rx_[a-z_]+$|^OnChipReset$|^GPS_(START|STOP|CLEANUP)$|^(start|stop)SvStatus$|^daemon_exit_(gpsd|lhd)=[0-9]+$|^sensor_(abi_v1_local|abi_failed|default_unavailable|list_empty|queue_v1_local|queue_abi_failed|enable_invalid_handle|disable_invalid_handle)$|^ril_(local_open|local_callback|local_close|send_unavailable|filter_unavailable|reconnect_unavailable|open_rejected)$|^lhd_wake (acquire|release) (LHD|GPSD|SUPL) errno=[0-9]+$|CANNOT LINK EXECUTABLE|Fatal signal [0-9]+' |sort -u || true
}
run lhd "$((duration+17))" /vendor/etc/gnss/lhd.conf 9<&- &
lp=$!
sleep 2
run gpsd "$((duration+13))" -c /vendor/etc/gnss/gps.xml 9<&- &
gp=$!
sleep 4
for proc in gpsd lhd; do
    pid=$(cat "$proc.pid")
    if test -d "/proc/$pid" && grep -q "$PWD/$proc" "/proc/$pid/maps"; then
        echo "running=$proc wait=$(cat /proc/$pid/wchan)"
        ls -l "/proc/$pid/fd" |grep -oE '(/dev/(ttyBCM|bbd_control|binderfs/vndbinder)|/data/vendor/gps/[.][a-zA-Z_.]+)' |sort -u || true
    fi
done
if test "$diag" = 1; then
    phase=client
    receiver_snapshot
    (
        phase=active
        elapsed=0
        while test "$((elapsed+3))" -lt "$duration"; do
            sleep 3
            test ! -e client.done || break
            receiver_snapshot
            elapsed=$((elapsed+3))
        done
    ) &
    monitor=$!
fi
rc=0
if test "$adapter" = 2; then
    # Only gps-client gets the authenticated connection; the daemon processes
    # close it before starting. No private probe or re-created callback table.
    test "$PWD/gps-client" -ef /vendor/bin/panther_gnss/gps-client || exit 5
    timeout -k 1 63 env LD_LIBRARY_PATH="$PWD:/vendor/panther" /vendor/panther/linker64 \
        "$PWD/gps-client" "$PWD/gps.default.so" --broker-ipc "$rate" 3<&9 9<&- || rc=$?
elif test "$adapter" = 1; then
    # Ask the system loader first, then check the absolute path returns
    # the exact same vendor table. No fallback to the direct probe.
    timeout -k 1 "$((duration+8))" env LD_LIBRARY_PATH="$PWD/ohos-lib" ./adapter-probe "$duration" || rc=$?
else
    timeout -k 1 "$((duration+6))" env LD_LIBRARY_PATH="$PWD:/vendor/panther" /vendor/panther/linker64 "$PWD/gps-client" "$PWD/gps.default.so" "$duration" || rc=$?
fi
echo "client_exit=$rc"
for proc in gpsd lhd; do
    pid=$(cat "$proc.pid")
    if test -r "/proc/$pid/maps" && grep -q "$PWD/$proc" "/proc/$pid/maps"; then
        echo "after_cleanup=$proc"
        if test "$adapter" = 2; then
            # Retain the timeout watchdog as a final bound if TERM is ignored.
            kill -TERM "$pid" 2>/dev/null || true
            sleep 1
            if test -r "/proc/$pid/maps" && grep -Fq "$PWD/$proc" "/proc/$pid/maps"; then
                kill -KILL "$pid" 2>/dev/null || true
            fi
        fi
    fi
done
if test "$diag" = 1; then
    : >client.done
    phase=after
    receiver_snapshot
    wait "$monitor"
fi
wait "$gp"
wait "$lp"
echo STOPPED
