#!/bin/bash
# linker64 --list only. No provisioning, no storage service or TA invocation.
set -euo pipefail
serial=${1:?USB serial}
zip=${2:?trusty inputs zip}
out=${3:?new private directory}
python3 "$(dirname "$0")/trusty_stage.py" "$zip" "$out"
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/tipclist.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/tipclist\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f *.so storageproxyd trusty_apploader SHA256SUMS && cd / && rmdir $dir"' EXIT
for file in "$out"/*; do
    hdc -t "$serial" file send "$file" "$dir/${file##*/}"
done
phone "cd $dir || exit 1
set -eu
unset LD_PRELOAD
sha256sum -cs SHA256SUMS
for exe in storageproxyd trusty_apploader; do
    echo BEGIN \$exe
    LD_LIBRARY_PATH=\$PWD:/vendor/panther /vendor/panther/linker64 --list \$PWD/\$exe 2>&1
    echo LISTED \$exe
done" |tr -d '\r' |tee "$out/list.log"
grep -qx 'LISTED storageproxyd' "$out/list.log"
grep -qx 'LISTED trusty_apploader' "$out/list.log"
grep -Fq "libtrusty.so => $dir/libtrusty.so" "$out/list.log"
