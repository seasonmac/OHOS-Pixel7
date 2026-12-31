#!/bin/bash
# Build by default. Optional USB test connects and closes without sending any app.
set -euo pipefail
out=${1:?new output directory}
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -D_GNU_SOURCE \
    -O2 -Wall -Wextra -Werror "$(dirname "$0")/trusty_probe.c" -o "$out/probe"
"$sdk/llvm/bin/llvm-readelf" -h "$out/probe" |grep 'Machine:.*AArch64'
hash=$(LC_ALL=C shasum -a 256 "$out/probe" |cut -d' ' -f1)
echo "$hash"
if [[ $# == 1 ]]; then exit 0; fi
[[ $# == 2 ]]
serial=${2:?panther USB serial}
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
test "$(phone 'uname -r' |tr -d '\r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/tipc.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/tipc\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/probe || unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$serial" file send "$out/probe" "$dir/probe"
phone "chmod 700 $dir/probe && sha256sum $dir/probe" |grep "^$hash "
phone "$dir/probe" |tr -d '\r' |tee "$out/trusty.log"
grep -qx APPLOADER_CONNECTED_CLOSED "$out/trusty.log"
