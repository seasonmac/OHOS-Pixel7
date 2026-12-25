#!/bin/bash
# Compile and exercise the ICD privately. No system libraries are installed.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
target=${1:?panther serial}
out=${2:?new output directory}
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
cc=("$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2)
for mode in control candidate; do
    flags=''
    if [[ "$mode" == candidate ]]; then flags='-DPANTHER_EXTENDED_LINEAR'; fi
    "${cc[@]}" $flags -fPIC -shared -Wl,-z,defs,-soname,libpanther_icd.so \
        -o "$out/$mode.so" "$src/icd.c" -ldl
done
draw=()
if [[ ${DRAW_GRADIENT:-0} == 1 ]]; then
    bash "$src/gradient.sh" "$out"
    draw=(-DDRAW_GRADIENT -I"$out")
fi
"${cc[@]}" ${draw[@]+"${draw[@]}"} -DPANTHER_EXTENDED_LINEAR "$src/linear.c" -ldl -o "$out/linear"
phone() { hdc -t "$target" shell "$1"; }
hash() { LC_ALL=C shasum -a 256 "$1" |cut -d' ' -f1; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone "sha256sum /system/lib64/libpanther_icd.so"|grep -F "$(hash "$out/control.so")"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/vkbuf.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vkbuf\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/linear; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/linear" "$dir/linear"
phone "sha256sum $dir/linear"|grep -F "$(hash "$out/linear")"
phone "cd $dir && chmod 700 linear || exit 1
cat /proc/sys/kernel/random/boot_id
for i in 1 2 3; do ./linear; rc=\$?; echo rc=\$rc; test \$rc = 0 || break; done
cat /proc/sys/kernel/random/boot_id" |tee "$out/test.log"
test "$(head -1 "$out/test.log")" = "$(tail -1 "$out/test.log")"
test "$(grep -cx 'rc=0' "$out/test.log")" = 3
test "$(grep -c '^channel=.* mismatch=0$' "$out/test.log")" = 30
if [[ ${DRAW_GRADIENT:-0} == 1 ]]; then
    for fmt in 37 4 64; do
        test "$(grep -cx "gradient format=$fmt pixels=2475360 mismatch=0" "$out/test.log")" = 3
    done
fi
