#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-touch
bin=out/p1-touch/caps
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -O2 -Wall -Wextra -Werror tools/touch/caps.c -o "$bin"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
node=$(phone 'for p in /sys/class/input/event*/device; do
    if test "$(cat "$p/name")" = fts_ts; then
        case "$(readlink -f "$p")" in
            /sys/devices/platform/10d10000.spi/*) basename "${p%/device}";;
        esac
    fi
done' | tr -d '\r')
printf '%s\n' "$node" | grep -Ex 'event[0-9]+'
case "$node" in *[!a-z0-9]*) exit 1;; esac
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/ftscaps.XXXXXXXX'|tr -d '\r')
echo "$dir" | grep -Eq '^/data/local/tmp/ftscaps\.[a-zA-Z0-9]{8}$'
test "${#dir}" = 32
trap 'phone "unlink $dir/caps; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/caps"
phone "sha256sum $dir/caps"|grep -F "$(LC_ALL=C shasum -a 256 "$bin"|cut -d' ' -f1)"
result=$(phone "chmod 700 $dir/caps && $dir/caps /dev/input/$node && echo OK")
echo "$result"
echo "$result"|grep -qx OK
