#!/bin/bash
# Transport fault injection only. No HAL calls or hardware devices.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
dir=${2:?output directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p "$dir"
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
  -Wall -Wextra -Werror -pthread -static-libstdc++ "$(dirname "$0")/test_channel.cpp" -o "$dir/test-channel"
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
tmp=$(phone 'umask 077; mktemp -d /data/local/tmp/camchannel.XXXXXXXX')
[[ $tmp =~ ^/data/local/tmp/camchannel\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $tmp && rm -f test-channel && cd / && rmdir $tmp && echo CLEAN" |grep -qx CLEAN' EXIT
hdc -t "$serial" file send "$dir/test-channel" "$tmp/test-channel"
hash=$(shasum -a256 "$dir/test-channel" |cut -d' ' -f1)
phone "sha256sum $tmp/test-channel" |grep "^$hash "
phone "cd $tmp && chmod 700 test-channel && timeout 10 ./test-channel && echo CHANNEL_OK" |tee "$dir/channel.log"
grep -qx CHANNEL_OK "$dir/channel.log"
