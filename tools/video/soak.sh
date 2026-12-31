#!/bin/bash
set -euo pipefail
target=${1:?panther serial}
out=${2:?capture directory}
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
read -r app service < "$out/run.log"
[[ "$app" =~ ^pid=[0-9]+$ && "$service" =~ ^codec=[0-9]+$ ]]
test ! -e "$out/soak.log"
phone "p=${app#pid=}; c=${service#codec=}
for n in 1 2 3 4 5 6; do
    test \"\$(pidof org.panther.devprobe)\" = \"\$p\" || exit 1
    test \"\$(pidof av_codec_service)\" = \"\$c\" || exit 1
    cat /proc/uptime
    grep VmRSS /proc/\$p/status
    grep 'MFC-0$' /proc/interrupts
    hilog -x -P \"\$p\" -T DevVideo |tail -1
    sleep 15
done
hilog -x -P \"\$p\" -T DevVideo
hilog -x -P \"\$c\" |grep PantherMFC|tail -10
echo DONE" > "$out/soak.log"
grep -qx DONE "$out/soak.log"
