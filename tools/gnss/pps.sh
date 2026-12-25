#!/bin/bash
# Explicitly authorized temporary test only. No forced load and no GNSS power changes.
set -euo pipefail
serial=${1:?USB serial}
module=${2:?path to bbd_pps_gpio.ko}
symvers=${3:?path to kernel Module.symvers}
hash=$(python3 tools/gnss/pps_check.py "$module" "$symvers")
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END {exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/pps.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/pps\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/bbd_pps_gpio.ko || unlink $dir/bbd_pps_gpio.ko; rmdir $dir"' EXIT
hdc -t "$serial" file send "$module" "$dir/bbd_pps_gpio.ko"
phone "sha256sum $dir/bbd_pps_gpio.ko" |grep "^$hash "
log=$(phone "cd $dir || exit 1; $(cat tools/gnss/pps-device.sh)")
printf '%s\n' "$log"
grep -qx BOUND <<<"$log"
grep -qx RESTORED <<<"$log"
