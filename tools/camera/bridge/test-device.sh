#!/bin/bash
# Transport fault injection only. No HAL calls or hardware devices.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
dir=${2:?output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p "$dir"
for name in channel worker; do
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
  -Wall -Wextra -Werror -pthread -static-libstdc++ "$(dirname "$0")/test_${name}.cpp" -o "$dir/test-$name"
done
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
tmp=$(phone 'umask 077; mktemp -d /data/local/tmp/camchannel.XXXXXXXX')
[[ $tmp =~ ^/data/local/tmp/camchannel\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $tmp && rm -f test-channel test-worker && cd / && rmdir $tmp && echo CLEAN" |grep -qx CLEAN' EXIT
for name in channel worker; do
    hdc -t "$serial" file send "$dir/test-$name" "$tmp/test-$name"
    hash=$(shasum -a256 "$dir/test-$name" |cut -d' ' -f1)
    phone "sha256sum $tmp/test-$name" |grep "^$hash "
    marker=$(echo "$name" |tr a-z A-Z)_OK
    phone "cd $tmp && chmod 700 test-$name && timeout 10 ./test-$name && echo $marker" |tee "$dir/$name.log"
    grep -qx "$marker" "$dir/$name.log"
done
