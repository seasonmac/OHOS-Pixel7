#!/bin/bash
# Exercise startup and normal exit. The empty-list error is not a camera pass.
set -euo pipefail
cd "$(dirname "$0")/../.."
serial=${1:?panther serial}
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fence.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/fence\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/fence-probe $dir/fence-first $dir/list; rmdir $dir"' EXIT
for probe in fence-probe fence-first list; do
    file=out/p1-camera/$probe
    hdc -t "$serial" file send "$file" "$dir/$probe"
    phone "sha256sum $dir/$probe"|grep -F "$(LC_ALL=C shasum -a 256 "$file"|cut -d' ' -f1)"
done
log=$(phone "cd $dir && chmod 700 list fence-probe fence-first || exit 1
$(cat tools/camera/fence-device.sh)")
printf '%s\n' "$log"
grep -qx DONE <<<"$log"
test "$(grep -c 'separate=1 initialized=1/1 distinct=1$' <<<"$log")" = 10
test "$(grep -cx 'list=7400101 count=0' <<<"$log")" = 5
test "$(grep -cx 'release=0' <<<"$log")" = 5
