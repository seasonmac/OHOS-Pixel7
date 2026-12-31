#!/bin/sh
# Run from the host with the HDC target and compiled, silent renderer.
set -eu
target=${1:?specify HDC target}
binary=${2:?specify renderer}
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'umask 077; mktemp -d /data/local/tmp/devaudio.XXXXXX' | tr -d '\r')
printf '%s\n' "$dir" | grep -Eq '^/data/local/tmp/devaudio\.[A-Za-z0-9]{6}$'
test "${#dir}" = 31 || exit 2
trap 'remote "unlink $dir/render; rmdir $dir"' EXIT
hdc -t "$target" file send "$binary" "$dir/render"
hash=$(LC_ALL=C shasum -a 256 "$binary" | cut -d' ' -f1)
test -n "$hash"
remote "sha256sum $dir/render" | grep -q "^$hash "
run=$(cat "$(dirname "$0")/trace.sh")
remote "dir=$dir
$run" | tr -d '\r' | awk -f "$(dirname "$0")/pcm.awk"
