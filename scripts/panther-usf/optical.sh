#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
mkdir -p out/p1-als
bin=out/p1-als/optical
"$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android35-clang++" \
    -static-libstdc++ -std=c++17 -O2 -fno-rtti -fno-exceptions -Wall -Werror \
    -s scripts/panther-usf/optical.cpp -ldl -o "$bin"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/panther_usf/libusf.so' | grep '^ff84beb21ff53233cb7d47e016b138a16d260a173e1b02b80de6e33d8cc52093 '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/optical.XXXXXXXX'|tr -d '\r')
echo "$dir" | grep -Eq '^/data/local/tmp/optical\.[a-zA-Z0-9]{8}$'
test "${#dir}" = 32
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/probe"
phone "sha256sum $dir/probe"|grep -F "$(LC_ALL=C shasum -a 256 "$bin"|cut -d' ' -f1)"
output=$(phone "chmod 700 $dir/probe && LD_LIBRARY_PATH=/vendor/panther_usf /vendor/bin/panther_usf/linker64 $dir/probe; echo rc=\$?")
printf '%s\n' "$output"
test "$(printf '%s\n' "$output" | tr -d '\r' | tail -1)" = rc=0
