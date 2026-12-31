#!/bin/bash
# Start with a dedicated DevProbe video build installed but stopped, and the device asleep.
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?panther serial}
out=${2:?new output directory}
delay=${VIDEO_WAKE_DELAY:-3}
case "$delay" in 0.2|1|3) ;; *) echo "expected VIDEO_WAKE_DELAY=0.2, 1 or 3" >&2; exit 2;; esac
action=${VIDEO_WAKE_ACTION:-start}
case "$action" in start|swipe) ;; *) echo "expected VIDEO_WAKE_ACTION=start or swipe" >&2; exit 2;; esac
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'hidumper -s PowerManagerService -a "-s"' |grep 'Current State: SLEEP'
phone 'grep num_inst /sys/kernel/debug/mfc/mfc_info' | grep 'num_inst: 0,'
test -z "$(phone 'pidof org.panther.devprobe || true' |tr -d '[:space:]')"
dir=$(phone 'mktemp -d /data/local/tmp/videoWake.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/videoWake\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "aa force-stop org.panther.devprobe; power-shell suspend; rm -f $dir/*.jpeg $dir/resolve; rmdir $dir"
}
trap cleanup EXIT
hdc -t "$target" file send out/wifi/resolve "$dir/resolve" >/dev/null
phone "chmod 700 $dir/resolve; cat /proc/sys/kernel/random/boot_id; power-shell wakeup; sleep 1
aa start -b org.panther.devprobe -a EntryAbility --ps probe video; sleep 4" >"$out/run.log"
for round in 1 2 3 4 5; do
    for step in suspend resume; do
        phone "cd $dir || exit 1
round=$round
step=$step
delay=$delay
action=$action
$(cat tools/video/wake-device.sh)" >>"$out/run.log"
        if ! tail -1 "$out/run.log" |grep -qx "done $round $step"; then
            phone 'p=$(pidof org.panther.devprobe) && hilog -x -P "$p" -T DevLife,DevVideo' >"$out/lifecycle.log"
            exit 1
        fi
    done
    for phase in resumed playing; do
        hdc -t "$target" file recv "$dir/$round-$phase.jpeg" "$out/$round-$phase.jpeg" >/dev/null
    done
    echo "completed $round"
done
app=$(sed -nE 's/^state=AWAKE app=([0-9]+) .*/\1/p' "$out/run.log" | head -1)
[[ "$app" =~ ^[0-9]+$ ]]
phone "hilog -x -P $app -T DevLife,DevVideo" >"$out/lifecycle.log"
if [[ ${VIDEO_SOAK:-0} == 1 ]]; then
    phone "cd $dir || exit 1
$(cat tools/video/sample.sh)
for n in \$(seq 1 31); do
    test \"\$(pidof org.panther.devprobe)\" = \"\$p\"
    test \"\$(pidof av_codec_service)\" = \"\$codec\"
    sample loop-\$n
    grep VmRSS /proc/\$codec/status
    test \$n = 31 || sleep 10
done
echo DONE" >"$out/loop.log"
    grep -qx DONE "$out/loop.log"
    app=$(sed -nE '1s/^pid=([0-9]+) codec=[0-9]+$/\1/p' "$out/loop.log")
    [[ "$app" =~ ^[0-9]+$ ]]
    phone "hilog -x -P $app -T DevVideo" >"$out/events.log"
    for n in $(seq 1 31); do
        hdc -t "$target" file recv "$dir/loop-$n.jpeg" "$out/loop-$n.jpeg" >/dev/null
    done
fi
phone 'cat /proc/sys/kernel/random/boot_id' >>"$out/run.log"
bash tools/video/release.sh "$target" >>"$out/run.log"
