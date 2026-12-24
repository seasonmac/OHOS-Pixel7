#!/bin/bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
out=${2:?pass new log directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir "$out"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
    -O2 -DOPTICAL scripts/panther-usf/sdk-sample.c -lohsensor -o "$out/sdk-optical"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/optical.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/optical\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/sdk-optical" "$dir/probe"
phone "sha256sum $dir/probe"|grep -F "$(shasum -a 256 "$out/sdk-optical"|cut -d' ' -f1)"
for i in 1 2 3; do
    phone "chmod 700 $dir/probe && $dir/probe; echo rc=\$?" |tee "$out/$i.log"
done
python3 scripts/panther-usf/score_optical.py "$out"/{1,2,3}.log
