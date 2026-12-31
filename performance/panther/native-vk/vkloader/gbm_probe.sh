#!/bin/bash
# Run each allocator in a separate process. Never bind or install a library.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
target=${1:?panther serial}
lib=${2:?candidate display buffer vendor library}
out=${3:?new output directory}
phone() { hdc -t "$target" shell "$1"; }
hash() { LC_ALL=C shasum -a 256 "$1" |cut -d' ' -f1; }
original=89272d5ec77e40efe7787843cdd6677db9abc07004253dce5e1ef65d057db3aa
candidate=0193c23ebdbf3c972fd0519a0d3fab214232b80377444c8f20af3f3dc8ee2022
installed=/vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so
test "$(hash "$lib")" = "$candidate"
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
bash "$src/gradient.sh" "$out"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -I"$out" \
    -DGBM_PROBE -DDRAW_GRADIENT -DPANTHER_EXTENDED_LINEAR "$src/linear.c" -ldl -o "$out/linear"
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone "sha256sum $installed"|grep -F "$original"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/vkgbm.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vkgbm\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { unlink linear; unlink allocator.so; cd /; rmdir $dir; }"' EXIT
hdc -t "$target" file send "$out/linear" "$dir/linear"
hdc -t "$target" file send "$lib" "$dir/allocator.so"
phone "sha256sum $dir/linear"|grep -F "$(hash "$out/linear")"
phone "sha256sum $dir/allocator.so"|grep -F "$candidate"
phone "cd $dir && chmod 700 linear || exit 1
cat /proc/sys/kernel/random/boot_id
for i in 1 2 3; do
    for variant in control candidate; do
        ./linear \$variant; rc=\$?; echo rc=\$rc; test \$rc = 0 || exit 1
    done
done
cat /proc/sys/kernel/random/boot_id" |tee "$out/test.log"
phone "sha256sum $installed"|grep -F "$original"
python3 "$src/gbm_check.py" "$out/test.log"
