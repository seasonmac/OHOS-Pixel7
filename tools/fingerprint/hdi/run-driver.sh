#!/bin/bash
# Check installed ELF resolution only. Do not call the factory or Bind.
set -euo pipefail
export LC_ALL=C
serial=${1:?panther USB serial}
out=${2:?build-driver output}
src=$(cd "$(dirname "$0")" && pwd)
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
while read -r expected path; do
    phone "sha256sum $path" </dev/null |grep -Fx "$expected  $path"
done <"$src/vendor.sha256"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fpdriver.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/fpdriver\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f fp-driver && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hash=$(shasum -a256 "$out/fp-driver" |cut -d' ' -f1)
hdc -t "$serial" file send "$out/fp-driver" "$dir/fp-driver"
phone "sha256sum $dir/fp-driver" |grep "^$hash "
phone "set -eu
cd $dir
chmod 700 fp-driver
unset LD_PRELOAD LD_LIBRARY_PATH
cat /proc/sys/kernel/random/boot_id
test \"\$(cat /sys/module/goodixfp/refcnt)\" = 0
timeout -k 1 8 ./fp-driver load
test \"\$(cat /sys/module/goodixfp/refcnt)\" = 0
echo refs=0" |tee "$out/live.log"
grep -qx FP_DRIVER_LOAD_OK "$out/live.log"
grep -qx 'factory_resolved=1 factory_called=0 bind_called=0' "$out/live.log"
grep -qx refs=0 "$out/live.log"
