#!/bin/bash
# Use with this checkout's freshly installed test application.
set -euo pipefail
target=${1:?pass panther serial}
out=${2:?new directory}
mode=${3:-steady}
format=${4:-37}
images=${5:-4}
space=${6:-}
case "$format:$space" in
    64:early) [[ "$mode" = swipe && "$images" = 4 ]] || exit 2 ;;
    *:|64:sdr|64:pq|64:hlg|64:hlgNext|64:hlgAcquire|64:hlg3|64:hlg5) ;;
    *) exit 2 ;;
esac
[[ "$images" = 3 || "$images" = 4 || ( "$images" = 5 && "$space" = hlg5 ) ]] || exit 2
[[ "$format" =~ ^(4|37|43|44|50|58|64|97)$ ]] || exit 2
[[ "$mode" = steady || "$mode" = resume || "$mode" = wake || "$mode" = swipe ]] || exit 2
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
observe='sleep 9'
if [[ ${PACE_SAMPLE:-0} == 1 ]]; then
    floor=${PACE_FLOOR:-202000}
    [[ "$floor" == 202000 || "$floor" == 400000 ]] || exit 2
    panel=${PACE_PANEL:-0}
    [[ "$panel" == 0 || "$panel" == 1 ]] || exit 2
    observe="panel=$panel
floor=$floor
$(cat "$(dirname "$0")/gpu-sample.sh")
test \$? = 0 || exit 1"
fi
if [[ -n ${PACE_PRIORITY:-} ]]; then
    [[ $PACE_PRIORITY == 110 || $PACE_PRIORITY == 120 ]] || exit 2
    [[ -z ${QUEUE_TRACE_DIR:-} && ${PACE_SAMPLE:-0} == 1 ]] || exit 2
    observe="(
set -eu
target_prio=$PACE_PRIORITY
$(cat "$(dirname "$0")/priority-device.sh")
$observe
priority_is \$target_prio || exit 1
echo PRIORITY_END \$target_prio
)
test \$? = 0 || exit 1"
fi
if [[ -n ${PACE_MASK:-} ]]; then
    [[ $PACE_MASK == ff || $PACE_MASK == 3f ]] || exit 2
    [[ -z ${QUEUE_TRACE_DIR:-} && -z ${PACE_PRIORITY:-} && ${PACE_SAMPLE:-0} == 1 ]] || exit 2
    observe="(
set -eu
target_mask=$PACE_MASK
$(cat "$(dirname "$0")/affinity-device.sh")
$observe
check_masks || exit 1
echo MASK_END \$host \$target_mask \$threads
)
test \$? = 0 || exit 1"
fi
if [[ ${PACE_SUBMIT:-0} == 1 ]]; then
    [[ ${PACE_PANEL:-0} == 1 && ${PACE_SAMPLE:-0} == 1 && -z ${QUEUE_TRACE_DIR:-} ]] || exit 2
    observe="(
set -eu
trace=3
PACE_SUBMIT=1
rs=\$(pidof render_service)
$(cat "$(dirname "$0")/../launcher-trace.sh")
trap traceclose EXIT
traceinit
tracebegin
$observe
traceend
test \"\$(pidof render_service)\" = \"\$rs\"
)
test \$? = 0 || exit 1"
fi
if [[ -n ${QUEUE_TRACE_DIR:-} ]]; then
    [[ "$QUEUE_TRACE_DIR" =~ ^/data/local/tmp/queuetrace\.[a-zA-Z0-9]{8}$ ]] || exit 2
    [[ ${RENDER_SCHED:-0} =~ ^[01]$ ]] || exit 2
    observe="qdir=$QUEUE_TRACE_DIR
render_sched=${RENDER_SCHED:-0}
$(cat "$(dirname "$0")/queue-device.sh") >\$qdir/filtered &
capture_pid=\$!
(
$observe
)
sample_rc=\$?
wait \$capture_pid
trace_rc=\$?
cat \$qdir/filtered
test \$sample_rc = 0 && test \$trace_rc = 0 || exit 1"
fi
interrupt=''
delay=2
if [[ "$images" == 3 ]]; then delay=3; fi
if [[ "$mode" != steady ]]; then
    interrupt='sleep '"$delay"'
p=$(pidof org.panther.devprobe)
test -n "$p" || exit 1
tries=0
until hilog -x -P "$p" -T DevLife |grep -q "frame=121$"; do
    tries=$((tries+1))
    test "$tries" -le 12 && test "$(pidof org.panther.devprobe)" = "$p" || exit 1
    sleep 0.2
done
if hilog -x -P "$p" -T DevPresent |grep -q "presented=480"; then exit 1; fi
w=$(hidumper -s WindowManagerService -a "-a")
id=$(echo "$w" |grep -E "^devprobe0 +0 +$p " |sed -E "s/^devprobe0 +0 +[0-9]+ +([0-9]+) .*/\\1/")
test -n "$id" && echo "$w"|grep -qx "Focus window: $id" || exit 1
echo original=$p'
    if [[ "$mode" = wake || "$mode" = swipe ]]; then
        interrupt+='
hidumper -s PowerManagerService -a "-s" |grep "Current State: AWAKE" || exit 1
power-shell suspend
sleep 2
hidumper -s PowerManagerService -a "-s" |grep "Current State: SLEEP"
slept=$?
power-shell wakeup
sleep 1
test "$slept" = 0 || exit 1
hidumper -s PowerManagerService -a "-s" |grep "Current State: AWAKE" || exit 1
'
        if [[ "$mode" = swipe ]]; then
            interrupt+='w=$(hidumper -s WindowManagerService -a "-a")
lock=$(echo "$w" |sed -nE "s/^ScreenLockWindow +0 +[0-9]+ +([0-9]+) .*/\\1/p")
test -n "$lock" && echo "$w" |grep -qx "Focus window: $lock" || exit 1
echo swipe_from=$lock original_window=$id
uitest uiInput swipe 540 1900 540 550 1500 |grep -x "No Error" || exit 1
sleep 0.25
w=$(hidumper -s WindowManagerService -a "-a")
echo "$w" |grep -Eq "^devprobe0 +0 +$p +$id " && echo "$w" |grep -qx "Focus window: $id" || exit 1
echo swipe_to=$id'
        else
            interrupt+='aa start -b org.panther.devprobe -a EntryAbility --ps probe present'
        fi
    else
        interrupt+='
uitest uiInput keyEvent Home
sleep 2
aa start -b org.panther.devprobe -a EntryAbility --ps probe present'
    fi
fi
phone 'aa force-stop org.panther.devprobe; power-shell wakeup; sleep 1; cat /proc/sys/kernel/random/boot_id; aa start -b org.panther.devprobe -a EntryAbility --ps probe present --ps pixelFormat '"$format$space"'
'"$interrupt"'
'"$observe"'
p=$(pidof org.panther.devprobe); echo pid=$p; test -n "$p" || exit 1
tries=0
until hilog -x -P "$p" -T DevPresent |grep -q "presented=480"; do
    tries=$((tries+1))
    test "$tries" -le 12 && test "$(pidof org.panther.devprobe)" = "$p" || exit 1
    sleep 0.25
done
grep VmRSS /proc/$p/status; hilog -x -P "$p" -T DevPresent,DevProbe,DevLife,DevFormat,DevHDR,DevPace' > "$out/render.log"
tail -4 "$out/render.log"
if [[ ${PACE_SAMPLE:-0} == 1 ]]; then
    grep -qx "FLOOR $floor" "$out/render.log"
    if [[ "$floor" == 400000 ]]; then grep -qx 'RESTORED 202000' "$out/render.log"; fi
fi
if [[ "$mode" == wake || "$mode" == swipe ]]; then
    test "$(grep -c 'Current State: AWAKE' "$out/render.log")" = 2
    test "$(grep -c 'Current State: SLEEP' "$out/render.log")" = 1
fi
grep -q "swap=1080x2292 format=$format images=$images" "$out/render.log"
grep -q 'presented=480' "$out/render.log"
focused() {
    phone "hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 '" |
        awk -v p="$(sed -n 's/^pid=//p' "$out/render.log")" '$1=="devprobe0" && $3==p {w=$4} $1=="Focus" {f=$3} END {exit !(w && w==f)}'
}
focused
if [[ -n "$space" && "$space" != early ]]; then
    phone 'grep -E "format=|hdr_metadata|hdr_output|bpc=" /sys/kernel/debug/dri/0/state' >"$out/drm.log"
    focused
fi
dir=$(phone 'mktemp -d /data/local/tmp/present.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/present\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/frame.jpeg; rmdir $dir"' EXIT
phone "snapshot_display -f $dir/frame.jpeg" |grep 'success:'
focused
hdc -t "$target" file recv "$dir/frame.jpeg" "$out/frame.jpeg"
