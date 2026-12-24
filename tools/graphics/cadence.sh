#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
hz=${2:?pass 90 or 60}
x=${3:?Motion button center x}
y=${4:?Motion button center y}
case "$hz" in 60|90) ;; *) exit 2;; esac
case "$x$y" in *[!0-9]*) exit 2;; esac
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'umask 077; mktemp -d /data/local/tmp/cadence.XXXXXX' | tr -d '\r')
printf '%s\n' "$dir" | grep -Eq '^/data/local/tmp/cadence\.[A-Za-z0-9]{6}$'
test "${#dir}" = 30
trap 'remote "cd $dir && { rm -f mode vsync ticks; cd /; rmdir $dir; }"' EXIT
for app in mode vsync; do
    file=out/p1-live/$app
    hash=$(LC_ALL=C shasum -a 256 "$file" | cut -d' ' -f1)
    test -n "$hash"
    hdc -t "$target" file send "$file" "$dir/$app"
    remote "sha256sum $dir/$app" | grep -q "^$hash "
done
run=$(cat tools/graphics/cadence-device.sh)
remote "dir=$dir; hz=$hz; x=$x; y=$y
$run"
