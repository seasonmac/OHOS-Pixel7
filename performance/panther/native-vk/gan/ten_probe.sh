#!/bin/bash
# Cross-compile and run the hdr01 importer check without changing system libraries.
set -euo pipefail
# Pass --library instead of a serial to build only the candidate shared object.
serial=${1:?USB serial or --library}
out=${2:?new output directory}
tree=${3:?Skia header tree including out/panther/diag162.ahotwpad}
base=${4:?OHOS product tree with matching libc++ and hilog headers}
gan=$(cd "$(dirname "$0")" && pwd)
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
headers="$base/prebuilts/clang/ohos/linux-x86_64/llvm/include"
sys="$base/out/panther/packages/phone/system/lib64"
d="$tree/out/panther/diag162.ahotwpad"
lib=libskia_canvaskit.z.so
digest=4a35f58787aa0592abfc2ab42c98013ff56830ca2cfb236e05226fd43fb9b806
sha() { LC_ALL=C shasum -a256 "$1" |cut -d' ' -f1; }
phone() { hdc -t "$serial" shell "$1"; }
test "$(sha "$d/$lib")" = "$digest"
source_file=ten_probe.cpp
if [[ "$serial" == --library ]]; then
    source_file=native.cpp
else
    test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
    phone "sha256sum /system/lib64/$lib"|grep -F "$digest"
fi
mkdir "$out"
read -r -a flags <<<"$(head -1 "$d/gpu.ninja"|cut -d' ' -f3-)"
cc=("$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -fPIC)
"${cc[@]}" -c "$gan/driver.c" -o "$out/driver.o"
"${cc[@]}" -std=c++17 -nostdinc++ -isystem "$headers/libcxx-ohos/include/c++/v1" -isystem "$headers/c++/v1" \
    -I"$base/base/hiviewdfx/hilog/interfaces/native/innerkits/include" -I"$tree/third_party/skia/m133" \
    "${flags[@]}" -fno-rtti -fno-exceptions -fvisibility=hidden -fvisibility-inlines-hidden \
    -c "$gan/$source_file" -o "$out/native.o"
if [[ "$serial" == --library ]]; then
    "${cc[@]}" -shared -Wl,-z,defs,-soname,libpanther_vk.so "$out/native.o" "$out/driver.o" \
        -lvulkan "$d/$lib" "$sys/chipset-sdk-sp/libc++.so" -o "$out/libpanther_vk.so"
    sha "$out/libpanther_vk.so"
    exit 0
fi
bin="$out/ten_probe"
"${cc[@]}" -Wl,-z,defs "$out/native.o" "$out/driver.o" -lvulkan "$d/$lib" "$sys/chipset-sdk-sp/libc++.so" -o "$bin"
dir=$(phone 'mktemp -d /data/local/tmp/gan10.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/gan10\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/probe || unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$serial" file send "$bin" "$dir/probe"
phone "chmod 700 $dir/probe && sha256sum $dir/probe"|grep -F "$(sha "$bin")"
phone "cd $dir && cat /proc/sys/kernel/random/boot_id && ./probe && echo DONE" |tee "$out/run.log"
grep -qx DONE "$out/run.log"
grep -qx 'PASS RGBA8' "$out/run.log"
grep -qx 'PASS packed10' "$out/run.log"
test "$(grep -Ec '^frame=[0-7] max_error=[01]$' "$out/run.log")" = 8
