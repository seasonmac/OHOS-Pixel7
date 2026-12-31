#!/bin/bash
# Collect only the foreground DevProbe window and hardware decoder counters.
set -euo pipefail
target=${1:?panther serial}
out=${2:?new log directory}
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'mktemp -d /data/local/tmp/vid.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vid\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/*.jpeg; rmdir $dir"' EXIT
phone "cd $dir || exit 1
$(cat "$(dirname "$0")/sample.sh" "$(dirname "$0")/device.sh")" | tee "$out/run.log"
grep -qx DONE "$out/run.log"
for n in 1 2 3 4 5 6 7; do
    hdc -t "$target" file recv "$dir/$n.jpeg" "$out/$n.jpeg"
done
