#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=${1:?panther USB serial}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p2-formats
bin=out/p2-formats/buffers
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
    -O2 tools/graphics/present/buffers.c -lnative_buffer -o "$bin"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/vkbuf.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vkbuf\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/buffers; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/buffers" >&2
phone "sha256sum $dir/buffers" |grep -qF "$(LC_ALL=C shasum -a 256 "$bin"|cut -d' ' -f1)"
log=$(phone "cd $dir && chmod 700 buffers && ./buffers; echo result=\$?")
printf '%s\n' "$log"
grep -qx 'result=0' <<<"$log"
