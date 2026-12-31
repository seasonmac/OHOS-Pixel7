#!/bin/bash
set -euo pipefail
target=${1:?panther serial}
out=${2:?new directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir "$out"
mkdir -p "$out/surface/src"
sed -n '/^--- \/dev\/null/,$p' patches/0079-panther-hdr-metadata.patch | (cd "$out" && patch -p1 -f -F0)
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -std=c++17 \
    -static-libstdc++ -I"$out/surface/src" tools/graphics/present/metadata_ipc.cpp -ldl -o "$out/probe"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so' |grep -F 0193c23ebdbf3c972fd0519a0d3fab214232b80377444c8f20af3f3dc8ee2022
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/hdripc.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/hdripc\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/probe" "$dir/probe"
phone "sha256sum $dir/probe"|grep -F "$(LC_ALL=C shasum -a 256 "$out/probe"|cut -d' ' -f1)"
phone "cd $dir && chmod 700 probe || exit 1
cat /proc/sys/kernel/random/boot_id
for i in 1 2 3; do ./probe || exit 1; done
cat /proc/sys/kernel/random/boot_id" |tee "$out/test.log"
test "$(grep -c '^GBM 1080x2292 fmt=34 SCM_RIGHTS keys=5 erase=ok empty=ok bounds=ok closed=2' "$out/test.log")" = 3
test "$(head -1 "$out/test.log")" = "$(tail -1 "$out/test.log")"
