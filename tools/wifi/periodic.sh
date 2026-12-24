#!/system/bin/sh
set -eu
param get ohos.boot.hardware |grep -q '^panther'
hidumper -s PowerManagerService -a "-s" |grep -q 'Current State: SLEEP'
manager=$(pidof wifi_manager_service)
test -n "$manager"
trap 'power-shell timeout -r; power-shell suspend' EXIT
trap 'exit 1' HUP INT TERM
date "+BEGIN %m-%d %H:%M:%S"
power-shell wakeup
power-shell timeout -o 210000
gw=$(./resolve --wlan-gateway)
case "$gw" in ''|*[!0-9.]*) exit 2;; esac
for i in $(seq 1 36); do
 read u rest < /proc/uptime
 echo SAMPLE "$i" "$u" $(cat /sys/class/net/wlan0/operstate /sys/class/net/wlan0/carrier_changes)
 ping -I wlan0 -c 1 -W 1 "$gw" 2>&1 |grep -q 'bytes from' && echo REPLY || echo TIMEOUT
 ./connect || echo FAIL
 if test $((i%3)) = 0; then
  hidumper -s PowerManagerService -a "-s" |grep 'Current State' || true
  hilog -x -P "$manager" |grep -Ei 'SelfCureStateMachine: Periodic Arp Detection (success|failed)'|tail -5|cut -c1-112
 fi
 sleep 5
done
test "$(pidof wifi_manager_service)" = "$manager"
date "+END %m-%d %H:%M:%S"
echo COMPLETE
