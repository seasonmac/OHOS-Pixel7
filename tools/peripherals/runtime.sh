#!/bin/bash
# CP2A private inputs only. Do not start vendor services.
set -euo pipefail
serial=${1:?panther USB serial}
d=${2:?private archive directory}
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/cp2a.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/cp2a\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
hash=$(LC_ALL=C shasum -a256 "$d/runtime.tar"|cut -d' ' -f1)
hdc -t "$serial" file send "$d/runtime.tar" "$dir/runtime.tar"
phone "sha256sum $dir/runtime.tar"|grep "^$hash "
phone "cd $dir && mkdir work && cd work && tar xf ../runtime.tar || exit 1; $(cat tools/peripherals/runtime-device.sh)" | tee "$d/runtime.log"
grep -qx RESTORED "$d/runtime.log"
test "$(grep -c '^END .* 0$' "$d/runtime.log")" = 5
test "$(grep -cx 'gps_table_bytes=112 slots=13 init_called=0 start_called=0' "$d/runtime.log")" = 3
grep -qx 'LOAD goodix 0' "$d/runtime.log"
grep -qx 'LOAD camera 0' "$d/runtime.log"
