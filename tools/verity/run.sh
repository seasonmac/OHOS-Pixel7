#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?expected HDC target}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-live
bin=out/p1-live/verity-inventory
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c11 -O2 -Wall -Wextra -Werror tools/verity/inventory.c -o "$bin"
remote=$(hdc -t "$target" shell 'mktemp -d /data/local/tmp/verity.XXXXXXXX' | tr -d '\r\n')
case "$remote" in /data/local/tmp/verity.????????) ;; *) exit 1 ;; esac
trap 'hdc -t "$target" shell "unlink $remote/probe; rmdir $remote"' EXIT
hdc -t "$target" file send "$bin" "$remote/probe"
result=$(hdc -t "$target" shell "chmod 700 $remote/probe && $remote/probe && echo OK")
printf '%s\n' "$result"
printf '%s\n' "$result" | grep -qx OK
