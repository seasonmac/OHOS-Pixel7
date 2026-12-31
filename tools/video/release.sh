#!/bin/bash
# Stop only the dedicated DevProbe and observe codec cleanup for up to 15 s.
set -euo pipefail
target=${1:?panther serial}
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
log=$(phone 'c=$(pidof av_codec_service)
test -n "$c" || exit 1
aa force-stop org.panther.devprobe
i=0
while [ "$i" -le 15 ]; do
    echo elapsed=$i
    test "$(pidof av_codec_service)" = "$c" || exit 1
    grep "num_inst:" /sys/kernel/debug/mfc/mfc_info
    if grep -q "num_inst: 0," /sys/kernel/debug/mfc/mfc_info && [ -d /proc/$c/fd ] &&
       ! ls -l /proc/$c/fd |grep -q "/dev/video6$"; then
        echo released
        break
    fi
    i=$((i+1))
    sleep 1
done')
printf '%s\n' "$log"
grep -qx released <<<"$log"
