set -eu
set +C
cd /sys/kernel/tracing/instances
mkdir join279_$$
g=/data/local/tmp/graphic279_$$
test ! -e "$g"
sig="$g.sig"
ring="$g.ring"
test ! -e "$sig" && test ! -e "$ring"
statfile=/proc/RSID/task/COMPID/stat
identity=$(cut -d" " -f1-2,22 "$statfile")
mask(){ grep '^Cpus_allowed_list:' /proc/RSID/task/COMPID/status | cut -f2; }
same(){ test "$(cut -d' ' -f1-2,22 "$statfile")" = "$identity"; }
restore280(){
    if [ "ARM280" = 1 ] && same && [ "$(mask)" = 0-5 ];then taskset -p ff COMPID >/dev/null;fi
}
trap 'restore280;for f in "$sig" "$ring";do if test -f "$f";then unlink "$f";fi;done;cd /sys/kernel/tracing/instances;echo 0 >join279_$$/tracing_on;rmdir join279_$$;if test -f "$g";then unlink "$g";fi' EXIT
cd join279_$$
echo 0 >tracing_on
echo mono >trace_clock
echo 4096 >buffer_size_kb
tid=THREAD
comp=COMPID
host=HOSTID
test "$(cat /proc/$comp/comm)" = CompThread_0
test "$(pidof composer_host)" = "$host"
test "$(cat /sys/kernel/tracing/tracing_on)" = 0
test "$(cat /proc/$tid/comm)" = RSUniRenderThre
grep -Eq '^ *337: .*1c240000.drmdecon' /proc/interrupts
extra=""
wake=""
sys=""
for t in "$comp" WORKID $(ls /proc/$host/task);do
    extra="$extra || prev_pid == $t || next_pid == $t"
    wake="$wake || pid == $t"
    sys="$sys || common_pid == $t"
done
echo "common_pid == $comp || to_proc == $host || to_thread == $comp" >events/binder/binder_transaction/filter
echo "prev_pid == $tid || next_pid == $tid$extra" >events/sched/sched_switch/filter
echo "pid == $tid$wake" >events/sched/sched_wakeup/filter
echo 'irq == 337' >events/irq/irq_handler_entry/filter
for e in sys_enter sys_exit;do
    echo "(common_pid == $tid$sys) && (id == 29 || id == 98 || id == 68 || id == 211 || id == 73 || id == 207)" >events/raw_syscalls/$e/filter
    echo 1 >events/raw_syscalls/$e/enable
done
for e in dma_fence/dma_fence_wait_start dma_fence/dma_fence_wait_end drm/drm_vblank_event binder/binder_transaction sched/sched_switch sched/sched_wakeup irq/irq_handler_entry;do echo 1 >events/$e/enable;done
hitrace --trace_clock mono -t 4 -b 32768 -o "$g" graphic >/dev/null 2>&1 &
h=$!
sleep .45
test "$(cat /sys/kernel/tracing/tracing_on)" = 1
cat /sys/kernel/tracing/trace_clock
test "$(mask)" = 0-7
same
if [ "ARM280" = 1 ];then
    taskset -p 3f "$comp" >/dev/null
    test "$(mask)" = 0-5
fi
taskset 0e nice -n -10 /data/local/tmp/scan268 3 >"$sig" 2>&1 &
scan=$!
(
STREAM280
) >"$ring" &
ringpid=$!
echo 1 >tracing_on
cat /sys/kernel/debug/dri/0/crtc-0/frame_done_count
echo mode280_$(mask) >trace_marker
echo start274 >trace_marker
COMMAND >/dev/null
echo lifted279 >trace_marker
restore280
same
test "$(mask)" = 0-7
echo restored280 >trace_marker
wait "$h"
echo end274 >trace_marker
cat /sys/kernel/debug/dri/0/crtc-0/frame_done_count
echo 0 >tracing_on
sed -E 's/sys_enter: NR 29 \([^,]+, (0x)?(ffffffff)?(40086200|c03864bc)[,)].*/sys_enter: NR 29@\3/;s/(sys_enter: NR [0-9]+ ).*/\1/' trace
echo COMP279
grep -E "entries-in-buffer|-$comp .*tracing_mark_write: [BE]\||LOST " "$g" |sed -E 's/(tracing_mark_write: B\|[0-9]+\|H:)([^|: ]+).*/\1\2/'
echo GRAPHIC274
grep -E "entries-in-buffer|-$tid .*tracing_mark_write: [BE]\\||LOST " "$g" |sed -E 's/(tracing_mark_write: B\|[0-9]+\|H:)([^|: ]+).*/\1\2/'
wait "$scan"
wait "$ringpid"
echo SIGNATURE268
cat "$sig"
echo RING268
cat "$ring"
echo DONE274
