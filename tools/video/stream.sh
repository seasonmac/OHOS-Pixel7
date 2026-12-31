#!/bin/bash
set -euo pipefail
target=${1:?serial}
out=${2:?new directory}
clip=${3:?edge.mp4}
mode=${4:-}
[[ -z "$mode" || "$mode" == --offline || "$mode" == --wlan || "$mode" == --outage || "$mode" == --seek ]] || exit 2
hash=8f58b7a9c93527c2bba598f0550745e845999559874c094e95f94c718c4d9351
test "$(LC_ALL=C shasum -a 256 "$clip"|cut -d' ' -f1)" = "$hash"
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
for item in cut edge; do
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
        -O2 -DCHECK_PHASE "$(dirname "$0")/$item.c" -o "$out/$item"
done
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'mktemp -d /data/local/tmp/stream.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/stream\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/cut $dir/edge $dir/clip.mp4 $dir/events $dir/monitor $dir/online $dir/down $dir/station $dir/resolve; rmdir $dir"' EXIT
cp "$clip" "$out/clip.mp4"
files=(cut edge clip.mp4)
if [[ "$mode" == --wlan || "$mode" == --outage ]]; then
    cp out/wifi/{resolve,station} "$out/"
    files+=(resolve station)
fi
for f in "${files[@]}"; do
    hdc -t "$target" file send "$out/$f" "$dir/$f"
    phone "sha256sum $dir/$f" |grep -F "$(LC_ALL=C shasum -a 256 "$out/$f"|cut -d' ' -f1)"
done
phone "cd $dir && chmod 700 edge cut || exit 1
mode=$mode
$(cat "$(dirname "$0")/wlan-device.sh")
$(cat "$(dirname "$0")/stream-device.sh")" >"$out/run.log"
tail -10 "$out/run.log"
grep -qx DONE "$out/run.log"
