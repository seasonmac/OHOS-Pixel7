set -eu
# Run on the test phone with OHbili installed and the launcher unlocked.
d="${1:?new trace directory under /data/local/tmp}"
case "$d" in /data/local/tmp/*) ;; *) exit 2;; esac
mkdir "$d"
pid=$(pidof composer_host)
test -n "$pid"
ls -l /proc/$pid/fd|grep /dev/dri
inst=/sys/kernel/tracing/instances/panther_display_$$
mkdir "$inst"
recording=0
cleanup(){
 if test "$recording" = 1;then hitrace --trace_finish -o "$d/partial.trace" || true;fi
 echo 0 >"$inst/tracing_on"
 cd /
 rmdir "$inst"
}
trap cleanup EXIT
cd "$inst"
echo 0 > tracing_on
echo boot >trace_clock
echo 1024 > buffer_size_kb
for t in /proc/$pid/task/*;do echo "${t##*/}" >>set_event_pid;done
if test -e options/event-fork; then echo 1 >options/event-fork;fi
cat set_event_pid
for ev in sys_enter sys_exit;do
 echo 'id == 29' >events/raw_syscalls/$ev/filter
 echo 1 >events/raw_syscalls/$ev/enable
done
power-shell wakeup
sleep 1
hitrace --trace_begin -b 32768 graphic animation
recording=1
echo 1 > tracing_on
for i in 1 2 3; do
 aa start -a EntryAbility -b com.wathinst.ohbili
 sleep 1
 power-shell suspend
 sleep 1
 power-shell wakeup
 sleep 1
 aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher
 sleep 1
done
echo 0 > tracing_on
cat trace >"$d/drm.raw"
hitrace --trace_finish -o "$d/drm.trace"
recording=0
test "$(pidof composer_host)" = "$pid"
echo DRM_OK
