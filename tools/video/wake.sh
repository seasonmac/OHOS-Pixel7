#!/bin/bash
# Start with a dedicated DevProbe video build installed but stopped, and the device asleep.
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?panther serial}
out=${2:?new output directory}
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
$(cat tools/video/wake-device.sh)" >>"$out/run.log"
        tail -1 "$out/run.log" |grep -qx "done $round $step"
    done
    for phase in resumed playing; do
        hdc -t "$target" file recv "$dir/$round-$phase.jpeg" "$out/$round-$phase.jpeg" >/dev/null
    done
    echo "completed $round"
done
phone 'cat /proc/sys/kernel/random/boot_id' >>"$out/run.log"
bash tools/video/release.sh "$target" >>"$out/run.log"
