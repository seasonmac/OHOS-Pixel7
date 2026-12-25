#!/bin/bash
serial=${1:?USB serial}
d=${2:?private test directory}
set -euo pipefail
export LC_ALL=C
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
tmp=$(phone 'umask 077; mktemp -d /data/local/tmp/camqueue.XXXXXXXX')
[[ $tmp =~ ^/data/local/tmp/camqueue\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $tmp && rm -f queue-probe && cd / && rmdir $tmp && echo CLEAN" |grep -qx CLEAN' EXIT
hdc -t "$serial" file send "$d/queue-probe" "$tmp/queue-probe"
hash=$(shasum -a256 "$d/queue-probe" |cut -d' ' -f1)
phone "sha256sum $tmp/queue-probe" |grep "^$hash "
phone "cd $tmp && chmod 700 queue-probe && cat /proc/sys/kernel/random/boot_id && LD_LIBRARY_PATH=/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk timeout 10 ./queue-probe; echo exit=\$?" |tee "$d/queue.log"
grep -qx 'transport=seqpacket sealed=16 worker_reaped=1' "$d/queue.log"
grep -qx 'queue=verified size=640x480 nv12=8 nv21=8 acquired=16 released=16' "$d/queue.log"
grep -qx 'exit=0' "$d/queue.log"
