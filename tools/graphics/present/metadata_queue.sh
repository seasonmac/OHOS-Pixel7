#!/bin/bash
# Isolated executables only. The system linker configuration is never modified.
set -euo pipefail
serial=${1:?panther serial}
libs=${2:?directory with verified server candidates}
d=${3:?new run directory}
s=tools/graphics/present
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
shader=${SHADER_DIR:-out/p2-present}
phone() { hdc -t "$serial" shell "$1"; }
hash() { LC_ALL=C shasum -a 256 "$1" |cut -d' ' -f1; }
test "$(hash "$libs/libsurface.z.so")" = efc7d7fc22026e4de449e9aed024db11e903806cac6e608a8514b6a0be33793a
test "$(hash "$libs/libvulkan_swapchain.so")" = ff7a3a594958d3ed722607e10e097bfcb96ac4737ee20e5ffdd36ae79c8d2d44
mkdir "$d"
flags=(--target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Werror)
"$sdk/llvm/bin/clang" "${flags[@]}" -I"$shader" -std=c11 -D_GNU_SOURCE -DQUEUE_PROBE=1 -DHDR_PROBE=1 \
    -DMIN_IMAGES=0 -c "$s/present.c" -o "$d/present.o"
"$sdk/llvm/bin/clang++" "${flags[@]}" -std=c++17 -static-libstdc++ "$s/metadata_queue.cpp" "$s/hdr_buffer.cpp" \
    "$d/present.o" "$libs/libsurface.z.so" -lnative_image -lipc_capi -ldl -lvulkan -lnative_vsync -lhilog_ndk.z -o "$d/queue"
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/chipset-sdk-sp/libsurface.z.so' |grep -F edf40c1cf8d77d03cb867f55e8faa2e2a90ab99c967966d2ab6953cddbbdba8d
phone 'sha256sum /system/lib64/libvulkan_swapchain.so' |grep -F 793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/hdrqueue.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/hdrqueue\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { for file in queue libsurface.z.so libvulkan_swapchain.so fence-probe fence-first list; do test ! -f \$file || unlink \$file; done; cd /; rmdir $dir; }"' EXIT
for file in "$libs/libsurface.z.so" "$libs/libvulkan_swapchain.so" "$d/queue" out/p1-camera/{fence-probe,fence-first,list}; do
    dest="$dir/${file##*/}"
    hdc -t "$serial" file send "$file" "$dest"
    phone "sha256sum $dest"|grep -F "$(hash "$file")"
done
phone "cd $dir && chmod 700 queue fence-probe fence-first list || exit 1
set -e
cat /proc/sys/kernel/random/boot_id
for i in 1 2 3; do
    ./queue control
    LD_LIBRARY_PATH=$dir ./queue candidate
done
cat /proc/sys/kernel/random/boot_id
echo DONE" >"$d/queue.log"
tail -6 "$d/queue.log"
grep -qx DONE "$d/queue.log"
test "$(grep -cx 'queue done' "$d/queue.log")" = 6
test "$(grep -c '^frame=' "$d/queue.log")" = 384
test "$(head -1 "$d/queue.log")" = "$(tail -2 "$d/queue.log"|head -1)"
phone "cd $dir || exit 1
export LD_LIBRARY_PATH=$dir
$(cat tools/camera/fence-device.sh)" >"$d/fence.log"
grep -qx DONE "$d/fence.log"
test "$(grep -c "first=$dir/libsurface.z.so .*separate=1 initialized=1/1 distinct=1$" "$d/fence.log")" = 10
test "$(grep -cx 'list=7400101 count=0' "$d/fence.log")" = 5
test "$(grep -cx 'release=0' "$d/fence.log")" = 5
echo 'queue and exit checks passed'
