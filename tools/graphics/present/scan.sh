#!/bin/bash
# Run only with the disposable SCAN_IDS=1 Vulkan HAP.
set -euo pipefail
target=${1:?serial}
out=${2:?new directory}
mode=${3:-short}
case "$mode" in
    short|ijk) sample=0 ;;
    pilot|soak) sample=1 ;;
    *) exit 2 ;;
esac
ijk=0
script=scan-device.sh
if [[ "$mode" == ijk ]]; then
    ijk=1
    script=../../video/clock-device.sh
fi
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -DIJK_CLOCK="$ijk" -DSAMPLE_SOAK="$sample" -O2 -Wall -Wextra -Werror "$(dirname "$0")/scan.c" -o "$out/scan"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'power-shell dump -a' |grep 'Current State: SLEEP'
dir=$(phone 'mktemp -d /data/local/tmp/vkscan.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vkscan\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/scan; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/scan" "$dir/scan" >/dev/null
phone "cd $dir && chmod 700 scan || exit 1
mode=$mode
$(cat "$(dirname "$0")/soak-device.sh")
$(cat "$(dirname "$0")/$script")" >"$out/run.log"
grep -E '^pid=|^VmRSS|presented=|^DONE' "$out/run.log"
grep -qx DONE "$out/run.log"
