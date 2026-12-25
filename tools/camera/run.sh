#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
serial=${1:?panther serial}
probe=${2:-info}
[[ "$probe" = info || "$probe" = list || "$probe" = dma || "$probe" = identity ]] || exit 2
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/camlist.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/camlist\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/$probe; rmdir $dir"' EXIT
file=out/p1-camera/$probe
hdc -t "$serial" file send "$file" "$dir/$probe"
phone "sha256sum $dir/$probe"|grep -F "$(LC_ALL=C shasum -a 256 "$file"|cut -d' ' -f1)"
log=$(phone "cd $dir && chmod 700 $probe || exit 1
cat /proc/sys/kernel/random/boot_id
pidof camera_service
for i in 1 2 3; do ./$probe; rc=\$?; echo rc=\$rc; test \$rc = 0 || break; sleep 1; done
pidof camera_service
cat /proc/sys/kernel/random/boot_id")
printf '%s\n' "$log"
test "$(grep -cx 'rc=0' <<<"$log")" = 3
test "$(head -1 <<<"$log")" = "$(tail -1 <<<"$log")"
pid=$(sed -n '2p' <<<"$log")
[[ "$pid" =~ ^[0-9]+$ ]]
test "$(tail -2 <<<"$log"|head -1)" = "$pid"
