# Run in a private staging directory via USB HDC. No persistent init changes.
set -eu
cd "${1:?staging directory}"
service=wifi_manager_service
lib=/system/lib64/libwifi_manager_service.z.so
stock=6b8be89442af7dbd7be93484d3ba2167ce5ec3f99f9c211d5bbcfa60aca7fd9f
trial=46282208d02d318e4f11b6b9070ece7a74c78145d9b088d0356eb129cde1d44b
digest() { sha256sum "$1" |grep -q "^$2 "; }
mapped() {
    pid=$(pidof "$service") || return 1
    test -n "$pid" && digest "/proc/$pid/root$lib" "$1" &&
        grep -F " $2 " "/proc/$pid/maps" |grep -qF "$lib"
}
online() {
    test "$(cat /sys/class/net/wlan0/operstate 2>/dev/null)" = up &&
        test "$(./station state)" = active=1 && ./connect
}
wait_up() {
    for n in $(seq 1 40); do
        if mapped "$1" "$2" && online; then echo ONLINE "$pid" "$1" "$2"; return 0; fi
        sleep 1
    done
    return 1
}
stop_wifi() {
    prior=$(pidof "$service") || return 0
    begetctl stop_service "$service" || echo STOP_RC "$?"

    for n in $(seq 1 40); do
        if test "$(pidof "$service" || true)" != "$prior"; then return 0; fi
        sleep 0.25
    done
    return 1
}
param get ohos.boot.hardware |grep -Eq "^panther *$"
power-shell dump -a |grep 'Current State: SLEEP'
test ! -e /sys/class/net/ap0
test "$(cat /sys/class/net/wlan1/operstate)" = down
test "$(readlink /proc/self/ns/mnt)" = "$(readlink /proc/$(pidof "$service")/ns/mnt)"
if grep -qF " $lib " /proc/mounts; then exit 1; fi
original=$(stat -c %i "$lib")
candidate=$(stat -c %i ./candidate)
digest "$lib" "$stock"
rounds='1 2 3'
miss=f9154974b595d2b0909254b9a4217c547aa7e4fa81b6906ab4e7eaea70ca8b7c
if digest ./candidate "$miss"; then
    test "${2:-}" = --miss || exit 1
    trial=$miss
    rounds=1
elif digest ./candidate 5d6caff002ff4b3f2d4d9eadb5fdd73172dc1573d95aeb0271cbfc6bb530572e; then
    trial=5d6caff002ff4b3f2d4d9eadb5fdd73172dc1573d95aeb0271cbfc6bb530572e
fi
digest ./candidate "$trial"
if test "${2:-}" = --miss; then test "$trial" = "$miss" || exit 1; fi
mapped "$stock" "$original"
online
cat /proc/sys/kernel/random/boot_id
echo ORIGINAL "$pid" "$original"
restore() {
    trap - EXIT
    trap '' HUP INT TERM
    set +e
    # The old process still maps this inode. Detach before signalling init:
    # a service which is automatically restarted must see the stock path.
    if test "$(stat -c %i "$lib")" = "$candidate" &&
        grep -Fq "/${PWD##*/}/candidate $lib " /proc/self/mountinfo; then
        umount -l "$lib" || echo UNMOUNT_FAILED
    fi
    if digest "$lib" "$stock"; then
        if ! mapped "$stock" "$original"; then
            if pidof "$service" >/dev/null; then stop_wifi; fi
            if ! pidof "$service" >/dev/null; then begetctl start_service "$service"; fi
        fi
        if wait_up "$stock" "$original" && ! grep -qF " $lib " "/proc/$pid/mountinfo"; then
            echo RESTORED
        fi
    fi
    power-shell suspend
    cat /proc/sys/kernel/random/boot_id
}
trap restore EXIT
trap 'exit 1' HUP INT TERM
mount --bind "$PWD/candidate" "$lib"
digest "$lib" "$trial"
echo BOUND "$candidate"
stop_wifi
if ! pidof "$service" >/dev/null; then begetctl start_service "$service" || echo START_RC "$?"; fi
wait_up "$trial" "$candidate"
manager=$pid
# Allow the station API to publish the association before sampling its BSSID.
sleep 4
for round in $rounds; do
    power-shell wakeup
    sleep 1
    power-shell dump -a |grep 'Current State: AWAKE'
    echo BEGIN "$round"
    cycle_rc=0
    sh reconnect.sh || cycle_rc=$?
    echo RC:"$cycle_rc"
    ./station state
    cat /sys/class/net/wlan0/operstate /sys/class/net/wlan0/carrier_changes
    echo END "$round"
    mapped "$trial" "$candidate" && test "$pid" = "$manager" || exit 1
    power-shell dump -a |grep 'Current State: AWAKE'
    hilog -x -P "$pid" -v monotonic |sed -nE 's/^ *([0-9.]+).*ScanService:.*Panther history (scan queued|unavailable).*/HISTORY \1 \2/p' |tail -6
    hilog -x -P "$pid" -v monotonic |sed -nE 's/^ *([0-9.]+).*ScanService:.*(StartSystemTimerScan, scanTime: [0-9]+|Enter StopSystemScan|Enter SingleScan|Enter HandleDisconnectedScanTimeout).*/TIMER \1 \2/p' |tail -18
    if test "$trial" = "$miss"; then
        hilog -x -P "$pid" -v monotonic |sed -nE 's/^ *([0-9.]+).*ScanService:.*Panther diagnostic nonhistory scan queued.*/MISS \1/p'
    fi
    sh radio.sh
    dmesg |sed -nE 's/^\[ *([0-9.]+)\].*wl_scan_prep : n_channels:([0-9]+).*/CHANNELS \1 \2/p'
    test "$cycle_rc" = 0 || exit 1
done
echo TRIAL_COMPLETE
