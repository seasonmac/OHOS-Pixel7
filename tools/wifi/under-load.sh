#!/bin/bash
# Probe only the existing wlan0 default gateway during foreground DevProbe.
set -euo pipefail
target=${1:?serial}
out=${2:?new log}
test ! -e "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
dir=$(phone 'mktemp -d /data/local/tmp/wlprobe.XXXXXXXX' |tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/wlprobe\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/resolve; rmdir $dir"' EXIT
hdc -t "$target" file send out/wifi/resolve "$dir/resolve" >/dev/null
phone "cd $dir && chmod 700 resolve || exit 1
"'set -eu
p=$(pidof org.panther.devprobe)
m=$(pidof wifi_manager_service)
gw=$(./resolve --wlan-gateway)
case "$gw" in ""|*[!0-9.]*) exit 1;; esac
echo pid=$p
for i in $(seq 1 120); do
    test "$(pidof org.panther.devprobe)" = "$p"
    read t rest </proc/uptime
    read state </sys/class/net/wlan0/operstate
    read changes </sys/class/net/wlan0/carrier_changes
    reply=$(ping -I wlan0 -c 1 -W 1 "$gw" 2>&1 |sed -nE "s/.*bytes from .*time=([0-9.]+) ms.*/\1/p")
    echo probe "$i" "$t" "$state" "$changes" "${reply:-timeout}"
    sleep 1
done
test "$(pidof wifi_manager_service)" = "$m"
test "$(./resolve --wlan-gateway)" = "$gw"
echo DONE' >"$out"
grep -qx DONE "$out"
