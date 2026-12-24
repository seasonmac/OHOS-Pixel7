#!/bin/bash
# Use with this checkout's freshly installed test application.
set -euo pipefail
target=${1:?pass panther serial}
out=${2:?new directory}
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'aa force-stop org.panther.devprobe; power-shell wakeup; sleep 1; cat /proc/sys/kernel/random/boot_id; aa start -b org.panther.devprobe -a EntryAbility --ps probe present; sleep 9; p=$(pidof org.panther.devprobe); echo pid=$p; test -n "$p" || exit 1; grep VmRSS /proc/$p/status; hilog -x -P "$p" -T DevPresent,DevProbe' > "$out/render.log"
tail -4 "$out/render.log"
grep -q 'presented=480' "$out/render.log"
focused() {
    phone "hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 '" |
        awk -v p="$(sed -n 's/^pid=//p' "$out/render.log")" '$1=="devprobe0" && $3==p {w=$4} $1=="Focus" {f=$3} END {exit !(w && w==f)}'
}
focused
dir=$(phone 'mktemp -d /data/local/tmp/present.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/present\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/frame.jpeg; rmdir $dir"' EXIT
phone "snapshot_display -f $dir/frame.jpeg" |grep 'success:'
focused
hdc -t "$target" file recv "$dir/frame.jpeg" "$out/frame.jpeg"
