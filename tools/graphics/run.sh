#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?Pass the panther HDC serial}
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'umask 077; mktemp -d /data/local/tmp/devgpu.XXXXXX' | tr -d '\r')
printf '%s\n' "$dir" | grep -Eq '^/data/local/tmp/devgpu\.[A-Za-z0-9]{6}$'
test "${#dir}" = 29
trap 'remote "cd $dir && { rm -f gles vk; cd /; rmdir $dir; }"' EXIT
status=0
for app in gles vk; do
    file=out/p1-live/$app
    hash=$(LC_ALL=C shasum -a 256 "$file" | cut -d' ' -f1)
    test -n "$hash"
    hdc -t "$target" file send "$file" "$dir/$app"
    remote "sha256sum $dir/$app" | grep -q "^$hash "
    log=$(remote "chmod 700 $dir/$app && $dir/$app; echo $app-rc=\$?" | tr -d '\r')
    printf '%s\n' "$log"
    printf '%s\n' "$log" | grep -qx "$app-rc=0" || status=1
done
exit "$status"
