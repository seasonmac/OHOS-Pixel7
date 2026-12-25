set -eu
test "$(readlink /proc/self/ns/net)" != "$outside"
test "$(readlink /proc/self/ns/mnt)" != "$mountns"
echo ISOLATED
unset LD_PRELOAD
spi=/sys/bus/spi/devices/spi5.0
sed -e "s|^LhePatch=.*|LhePatch=$PWD/SensorHub.patch|" \
    -e 's|^LogDirectory=.*|LogDirectory=/data/vendor/gps/|' lhd.conf >/vendor/etc/gnss/lhd.conf
sed -e 's/\(SuplEnable\|RtoEnable\|RtiEnable\|HttpSyncLto\|SuplUseApnNI\)="true"/\1="false"/g' \
    -e 's/LogEnabled="false"/LogEnabled="true"/;s/Log="JAVA"/Log="LOGCAT"/;s/LOG_INFO/LOG_ERROR/;s/LOG_NMEA | //;s|/sdcard/gps/broadcom/storage/|/data/vendor/gps/|' \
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
    (rc=0; timeout -k 1 "$limit" sh -c 'echo $$ >"$1.pid"; exec env LD_LIBRARY_PATH="$PWD:/vendor/panther" LD_PRELOAD="$PWD/lhd-stderr.so$extra" /vendor/panther/linker64 "$PWD/$@"' sh "$name" "$@" || rc=$?
    echo "daemon_exit_$name=$rc") 2>&1 |
        grep -oE 'hwservicemanager|hwbinder|[A-Za-z.]+radioExternal|[Cc]an.not open IPC communication channel|[Cc]an not open file|[Ff]ailed to [a-zA-Z_ ]+|[Ff]ail to [a-zA-Z_ ]+|[Nn]o such file or directory|[Cc]an.t open named pipe|[a-zA-Z_ :]+([Ee]rror|[Ff]ailed|[Uu]nable|[Ff]atal|[Ee]xit|[Aa]bort)[a-zA-Z_ :]*|daemon_exit_[a-z]+=[0-9]+|sensor_abi_v1_local|sensor_abi_failed|sensor_default_unavailable|sensor_list_empty|sensor_queue_v1_local|sensor_queue_abi_failed|sensor_enable_invalid_handle|sensor_disable_invalid_handle|ISensorManager::fromBinder returned nullptr manager|Check failed|assertion failed|ThreadPool|CUSTDEVS: [a-zA-Z_]+|AIBinder_linkToDeath returned -?[0-9]+|getSensorList failed|setFoldStateListener\(\) failed|standalone_sensorservice_unavailable|binder_wait=[a-zA-Z0-9._/]+|lhd_wake (acquire|release) [A-Za-z_]+ errno=[0-9]+|ESW:READY|ESW:NOTREADY|ESW:CRASHED|OnLhReady|CANNOT LINK EXECUTABLE|cannot locate symbol "[A-Za-z0-9_]+"|Fatal signal [0-9]+|vndservicemanager is not started|Waiting 1s on context|[A-Za-z0-9_]+::Init|[A-Za-z0-9_]+::OnIpcConnect|GPS_START|GPS_STOP|[Pp]ermission denied' |sort -u || true
}
run lhd 24 /vendor/etc/gnss/lhd.conf &
lp=$!
sleep 2
run gpsd 20 -c /vendor/etc/gnss/gps.xml &
gp=$!
sleep 4
for proc in gpsd lhd; do
    pid=$(cat "$proc.pid")
    if test -d "/proc/$pid" && grep -q "$PWD/$proc" "/proc/$pid/maps"; then
        echo "running=$proc wait=$(cat /proc/$pid/wchan)"
        ls -l "/proc/$pid/fd" |grep -oE '(/dev/(ttyBCM|bbd_control|binderfs/vndbinder)|/data/vendor/gps/[.][a-zA-Z_.]+)' |sort -u || true
    fi
done
rc=0
timeout -k 1 15 env LD_LIBRARY_PATH="$PWD:/vendor/panther" /vendor/panther/linker64 "$PWD/gps-client" "$PWD/gps.default.so" 10 || rc=$?
echo "client_exit=$rc"
wait "$gp"
wait "$lp"
echo STOPPED
