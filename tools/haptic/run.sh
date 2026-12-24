#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?expected HDC target}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-live
bin=out/p1-live/haptic-probe
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c11 -O2 -Wall -Wextra -Werror tools/haptic/probe.c -lohvibrator.z -o "$bin"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/haptic.XXXXXXXX'|tr -d '\r')
echo "$dir" | grep -Eq '^/data/local/tmp/haptic\.[a-zA-Z0-9]{8}$'
test "${#dir}" = 31
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/probe"
phone "sha256sum $dir/probe" | grep -F "$(LC_ALL=C shasum -a 256 "$bin" | cut -d' ' -f1)"
result=$(phone "chmod 700 $dir/probe && $dir/probe" || true)
printf '%s\n' "$result"
printf '%s\n' "$result" | grep -qx 'OHOS=PASS evdev=PASS'
