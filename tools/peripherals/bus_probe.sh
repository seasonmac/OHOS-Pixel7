#!/bin/bash
set -euo pipefail
serial=${1:?panther USB serial}
out=${2:?new directory}
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Wextra -Werror \
    tools/peripherals/bus_probe.c -o "$out/probe"
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/modules/goodixfp.ko'|grep '^45c29e006e1199b0876fde076579593a4ed8368adcbb7f7532cb51a26bfc991a '
phone 'sha256sum /vendor/modules/bcm47765.ko'|grep '^ff72fb9a8aca77028f693854b0df4cdaa48f15790050678daced84fae1aa6aa2 '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/busprobe.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/busprobe\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/probe || unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$serial" file send "$out/probe" "$dir/probe"
phone "chmod 700 $dir/probe && sha256sum $dir/probe"|grep "^$(LC_ALL=C shasum -a256 "$out/probe"|cut -d' ' -f1) "
phone "cd $dir || exit 1; $(cat tools/peripherals/bus-device.sh)" |tee "$out/bus.log"
grep -qx COMPLETE "$out/bus.log"
