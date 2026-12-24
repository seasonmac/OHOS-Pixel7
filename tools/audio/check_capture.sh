#!/bin/sh
set -eu
target=${1:?HDC target}
lib=${2:?capture shared library}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
host=$(mktemp -d)
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c11 -O2 -Wall -Wextra -Werror "$(dirname "$0")/load_capture.c" -ldl -o "$host/check"
dir=$(remote 'mktemp -d /data/local/tmp/cap.XXXXXXXX' | tr -d '\r')
printf '%s\n' "$dir" |grep -Eq '^/data/local/tmp/cap\.[A-Za-z0-9]{8}$'
trap 'remote "unlink $dir/check; unlink $dir/libaudio_capture_adapter.z.so; rmdir $dir"; unlink "$host/check"; rmdir "$host"' EXIT
push() {
    hdc -t "$target" file send "$1" "$dir/$2" >&2
    remote "sha256sum $dir/$2" |grep -q "^$(LC_ALL=C shasum -a256 "$1" |cut -d' ' -f1) "
}
push "$host/check" check
push "$lib" libaudio_capture_adapter.z.so
out=$(remote "cd $dir && chmod 700 check && LD_LIBRARY_PATH=/vendor/lib64:/system/lib64:/system/lib64/chipset-sdk ./check && echo RESOLVED")
printf '%s\n' "$out"
printf '%s\n' "$out" | tr -d '\r' | grep -qx RESOLVED
