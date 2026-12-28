#!/bin/sh
set -e
cd "${0%/*}"
for name; do
case "$name" in
iq*) b=com.qiyi.video.hmy;;
yk*) b=com.youku.next;;
*) exit 5;;
esac
mkdir "$name"
aa force-stop "$b"
sleep 2
if pidof "$b" >/dev/null; then exit 3; fi
date +%s%3N > "$name/start"
aa start -a EntryAbility -b "$b"
p=""
for i in $(seq 1 50);do p=$(pidof "$b") && break; sleep .025; done
test -n "$p"
echo "$name $p"
cat /sys/class/thermal/thermal_zone1/temp >"$name/temp"
cat /proc/$p/status >"$name/status"
cat /proc/$p/cgroup >"$name/cgroup"
sleep 4.35
for j in $(seq 1 13); do
date +%s%3N >>"$name/times"
snapshot_display -f "$PWD/$name/$j.jpeg" -w 270 -h 600 >/dev/null
sleep .24
done
sleep .4
hilog -x -P $p > "$name/log"
date +%s%3N >>"$name/start"
snapshot_display -f "$PWD/$name/home.jpeg" -w 270 -h 600 >/dev/null
aa force-stop "$b"
done
