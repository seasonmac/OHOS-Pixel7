#!/bin/sh
set -eu
target=${1:?HDC target}
cd "$(dirname "$0")/../.."
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-live
bin=out/p1-live/audio-routes
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -D_GNU_SOURCE -std=c11 -O2 -Wall -Wextra -Werror tools/audio/routes.c -o "$bin"
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'mktemp -d /data/local/tmp/aoc.XXXXXXXX' | tr -d '\r')
printf '%s\n' "$dir" |grep -Eq '^/data/local/tmp/aoc\.[A-Za-z0-9]{8}$'
trap 'remote "unlink $dir/routes; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/routes" >&2
remote "sha256sum $dir/routes" |grep -q "^$(LC_ALL=C shasum -a256 "$bin" |cut -d' ' -f1) "
remote "chmod 700 $dir/routes && $dir/routes && echo COMPLETE"
