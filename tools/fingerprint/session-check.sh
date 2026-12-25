#!/bin/bash
set -euo pipefail
serial=${1:?USB serial}
d=${2:?private workdir}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Wextra -Werror tools/fingerprint/trusty-session.c -o "$d/session"
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/tsess.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/tsess\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
hdc -t "$serial" file send "$d/session" "$dir/session"
hash=$(LC_ALL=C shasum -a256 "$d/session" |cut -d' ' -f1)
phone "sha256sum $dir/session" |grep "^$hash "
phone "cd $dir && chmod 700 session && ./session" |tee "$d/persist.log"
grep -qx PERSIST_READONLY_OK "$d/persist.log"
