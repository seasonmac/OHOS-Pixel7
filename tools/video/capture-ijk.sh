#!/bin/bash
set -euo pipefail
target=${1:?panther serial}
out=${2:?new directory}
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
    -O2 "$(dirname "$0")/edge.c" -o "$out/edge"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'mktemp -d /data/local/tmp/ijk.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/ijk\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/*.jpeg $dir/edge; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/edge" "$dir/edge"
phone "sha256sum $dir/edge"|grep -F "$(LC_ALL=C shasum -a 256 "$out/edge"|cut -d' ' -f1)"
phone "cd $dir && chmod 700 edge || exit 1
$(cat "$(dirname "$0")/ijk-device.sh")" > "$out/run.log"
tail -10 "$out/run.log"
grep -qx DONE "$out/run.log"
for n in 1 2 3; do
    hdc -t "$target" file recv "$dir/$n.jpeg" "$out/$n.jpeg"
done
