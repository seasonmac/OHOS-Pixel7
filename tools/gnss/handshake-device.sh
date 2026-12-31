set -eu
spi=/sys/bus/spi/devices/spi5.0
stats() {
    echo "standby_pin=$(cat "$spi/nstandby") request=$(cat "$spi/sspmcureq") refs=$(cat /sys/module/bcm47765/refcnt) messages=$(cat "$spi/statistics/messages") errors=$(cat "$spi/statistics/errors")"
}
idle() {
    if grep -q panther_gnss_ /sys/power/wake_lock; then return 1; fi
    test "$(cat "$spi/nstandby")" = 0
    test "$(cat "$spi/sspmcureq")" = 0
    test "$(cat /sys/module/bcm47765/refcnt)" = 0
    test -z "$(pidof lhd gpsd scd || true)"
}
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
stats
idle
test -c /dev/ttyBCM
test -c /dev/bbd_control
test -w "$spi/nstandby"
mkdir nv logs
sed -e "s|^LhePatch=.*|LhePatch=$PWD/SensorHub.patch|" \
    -e "s|^NvStorageDir=.*|NvStorageDir=$PWD/nv/|" \
    -e "s|^LogDirectory=.*|LogDirectory=$PWD/logs|" \
    -e 's/^LogEnabled=false/LogEnabled=true/' -e 's/^Log=JAVA/Log=LOGCAT/' \
    -e 's/^PpsEnable=true/PpsEnable=false/' lhd.conf >test.conf
chmod 700 lhd
cleanup() {
    if test -n "$(pidof lhd gpsd scd || true)" || test "$(cat /sys/module/bcm47765/refcnt)" != 0; then
        echo BUSY
        return 1
    fi
    if test "$(cat "$spi/nstandby")" = 1; then echo 0 >"$spi/nstandby"; fi
    sleep 1
    if grep -q panther_gnss_ /sys/power/wake_lock; then sleep 21; fi
    stats
    idle
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    echo RESTORED
}
trap cleanup EXIT
unset LD_PRELOAD
timeout -k 2 12 sh -c 'echo $$ >pid; exec env LD_PRELOAD="$PWD/lhd-stderr.so" LD_LIBRARY_PATH="$PWD:/vendor/panther" /vendor/panther/linker64 "$PWD/lhd" "$PWD/test.conf"' >console 2>&1 &
worker=$!
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do
    sleep 1
    stats
    if test "$i" = 3; then
        ls -la nv logs
        p=$(cat pid)
        if test -n "$p" && test -d "/proc/$p"; then
            for t in /proc/$p/task/*; do echo "$(cat "$t/comm") $(cat "$t/wchan")"; done
            ls -l /proc/$p/fd/ |grep -E 'socket|pipe|bbd|ttyBCM|/lhe[.]|binder' || true
        fi
    fi
    kill -0 "$worker" 2>/dev/null || break
done
rc=0
wait "$worker" || rc=$?
echo "exit=$rc"
wc -c console
grep -Ei 'lhd_wake|lhd_stderr|pipe|ipc|init|wait|gpio|dlopen|CANNOT LINK|error|failed|download|AsicVersion|BBD:|patch|abort|exception|denied' console |head -30
grep -Ei 'DownloadDone|Download.*(succeed|complete|fail)|AsicVersion|chip version|BBD:|Bbd::Open|Lhd.*(connect|ready)|[[:space:]]lhd_wake|^lhd_wake|LhePatch|LheFirmware|asic.*(version|connect)' console |tail -32
grep -Ei 'firmware|download|timed out|timeout|no response|fail|error' console |tail -14
if test -r /sys/devices/platform/bbd_pps/pps_assert; then cat /sys/devices/platform/bbd_pps/pps_assert; fi
grep -E 'ESW:|Bbd::Close|OnLhReady|GlLhdInterface::Init' console
grep 'Bbd::BbdPacket::OnRead' console |head -1
