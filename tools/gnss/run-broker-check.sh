#!/bin/bash
# Exercise only IPC with private addresses and no receiver process.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?build-broker-check output directory}
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnssipc.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnssipc\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f broker-check && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hash=$(shasum -a256 "$out/broker-check" |cut -d' ' -f1)
hdc -t "$serial" file send "$out/broker-check" "$dir/broker-check"
phone "sha256sum $dir/broker-check" |grep "^$hash "
phone "set -eu
cd $dir
chmod 700 broker-check
unset LD_PRELOAD LD_LIBRARY_PATH
cat /proc/sys/kernel/random/boot_id
node=/sys/bus/spi/devices/spi5.0/nstandby
test \"\$(cat \$node)\" = 0
rc=0
timeout -k 1 12 ./broker-check || rc=\$?
echo ipc_exit=\$rc
test \"\$(cat \$node)\" = 0
echo standby_unchanged=0" |tee "$out/ipc.log"
grep -qx 'broker_ipc=verified uid=1022 seqpacket=1 private_ns=1 fd9_to_3=1 receiver=off' "$out/ipc.log"
grep -qx 'ipc_exit=0' "$out/ipc.log"
grep -qx 'standby_unchanged=0' "$out/ipc.log"
