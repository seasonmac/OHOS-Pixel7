#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
b=com.ss.hm.ugc.aweme
m=/sys/class/devfreq/17000010.devfreq_mif
for name;do
 case "$name" in A[1-5]|P[1-5]) pulse=0;; B[1-5]) pulse=2.5;; C[1-5]) pulse=5;; *) exit 2;; esac
 mkdir "$name"
 aa force-stop "$b" >/dev/null
 sleep 2
 if pidof "$b" >/dev/null;then exit 4;fi
 test "$(cat $m/min_freq)" = 421000
 cat /sys/class/thermal/thermal_zone1/temp > "$name/temp"
 if [ "$pulse" != 0 ];then
  test "$(cat $m/max_freq)" -ge 2288000
  (
   trap 'if [ "$(cat $m/min_freq)" = 2288000 ];then echo 421000 >$m/min_freq;fi' EXIT
   echo 2288000 >$m/min_freq
   sleep "$pulse"
  ) &
 fi
 date +%s%3N > "$name/start"
 pid=""
 aa start -a MainAbility -b "$b"
 for i in $(seq 1 50);do pid=$(pidof "$b") && break; sleep .03;done
 test -n "$pid"
 echo "$pid" > "$name/pid"
 for i in $(seq 1 92);do
  echo "$(date +%s%3N) $(cat "$m/min_freq") $(cat "$m/cur_freq")"
  sleep .12
 done > "$name/freq"
 hilog -x -P "$pid" |grep -E 'AppSpawnChild id|js_environment300|JsUIAbility call js, name: onCreate|JsWindowStage: LoadContent|ArkUi flush first frame messages|mainPage lifecycle change to onShown' > "$name/log"
 date +%s%3N >> "$name/start"
 pidof "$b" |grep -w "$pid"
 echo "$name";cat "$name/log" |grep -E 'flush first frame|AppSpawnChild id'
 cat $m/min_freq
 aa force-stop "$b" >/dev/null
done
