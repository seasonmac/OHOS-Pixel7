#!/bin/bash
set -euo pipefail
target=${1:?serial}
out=${2:?new directory}
delay=${3:-750000}
[[ "$delay" =~ ^[0-9]{1,7}$ ]] && ((10#$delay <= 2000000)) || exit 2
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -Wall -Wextra -Werror -O2 -DDEVICE_AUDIO -Iports/phone/service \
    tools/sa30/preroll.cpp -lohaudio -o "$out/probe"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'mktemp -d /data/local/tmp/preroll.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/preroll\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/probe" "$dir/probe" >/dev/null
phone "sha256sum $dir/probe"|grep -q "^$(LC_ALL=C shasum -a 256 "$out/probe"|cut -d' ' -f1) "
phone "cd $dir && chmod 700 probe || exit 1
cat /proc/sys/kernel/random/boot_id
for rate in 44100 48000; do
    ./probe \$rate $delay || echo rejected
done
./probe && echo DONE" |tee "$out/run.log"
grep -qx DONE "$out/run.log"
test "$(grep -c '^rate=' "$out/run.log")" = 2
! grep -q rejected "$out/run.log"
