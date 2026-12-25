#!/bin/bash
set -euo pipefail
target=$1
base=$2
clip=$3
log=$4
mode=$5
case "$mode" in
    buffer|surface|seek) codec=HEVC ;;
    avc) codec=H264 ;;
    *) exit 2 ;;
esac
test ! -e "$log"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'grep "num_inst:" /sys/kernel/debug/mfc/mfc_info'|grep 'num_inst: 0,'
dir=$(phone 'mktemp -d /data/local/tmp/fcodec.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/fcodec\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/probe $dir/libfcodec.z.so $dir/sizes $dir/stream $dir/frames; rmdir $dir"' EXIT
for f in "$base"/{probe,libfcodec.z.so} "$clip"/{stream,sizes}; do
    name=${f##*/}
    hdc -t "$target" file send "$f" "$dir/$name" >/dev/null
    phone "sha256sum $dir/$name"|grep -qF "$(LC_ALL=C shasum -a 256 "$f"|cut -d' ' -f1)"
done
phone "cd $dir && chmod 700 probe || exit 1
grep 'MFC-0$' /proc/interrupts
./probe $dir/libfcodec.z.so $mode >frames 2>&1 &
p=\$!
for i in \$(seq 1 100); do
    grep 'DEC Normal, $codec Encoded Stream.*size: 1920x' /sys/kernel/debug/mfc/mfc_info && break
    kill -0 \$p 2>/dev/null || break
    sleep 0.04
done
wait \$p
echo rc=\$?
cat frames
grep 'MFC-0$' /proc/interrupts
grep 'num_inst:' /sys/kernel/debug/mfc/mfc_info" >"$log"
grep -v '^frame ' "$log" |tail -15
grep -qx rc=0 "$log"
