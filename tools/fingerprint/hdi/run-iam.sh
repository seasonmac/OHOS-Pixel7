#!/bin/bash
# Only read the HDI registry and versions. Never start an absent service.
set -euo pipefail
export LC_ALL=C
serial=${1:?panther USB serial}
out=${2:?build-iam output}
src=$(cd "$(dirname "$0")" && pwd)
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
for manifest in system iam; do
    while read -r expected path; do
        phone "sha256sum $path" </dev/null |grep -Fx "$expected  $path"
    done <"$src/$manifest.sha256"
done
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fpiam.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/fpiam\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f fp-iam && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hash=$(shasum -a256 "$out/fp-iam" |cut -d' ' -f1)
hdc -t "$serial" file send "$out/fp-iam" "$dir/fp-iam"
phone "sha256sum $dir/fp-iam" |grep "^$hash "
phone "set -eu
cd $dir
chmod 700 fp-iam
unset LD_PRELOAD LD_LIBRARY_PATH
cat /proc/sys/kernel/random/boot_id
timeout -k 1 12 ./fp-iam versions
echo IAM_QUERY_COMPLETE" |tee "$out/live.log"
grep -Fxq 'user_auth_interface_service remote=1 rc=0 version=4.1' "$out/live.log"
grep -Fxq 'pin_auth_interface_service remote=1 rc=0 version=3.0' "$out/live.log"
if grep -Fxq FP_HDI_ABSENT "$out/live.log"; then
    grep -Fxq 'user_probe=0 pin_probe=0 fp_probe=2' "$out/live.log"
else
    grep -Fxq 'fingerprint_auth_interface_service remote=1 rc=0 version=2.0' "$out/live.log"
    grep -Fxq FP_HDI_VERSION_OK "$out/live.log"
fi
grep -Fxq IAM_QUERY_COMPLETE "$out/live.log"
