#!/bin/bash
# From the original out/panther tree, with this folder's templates and patches.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
w=$(mktemp -d linear.XXXXXXXX)
echo "$w"
ln -s "$(command -v python3)" "$w/python"
export PATH="$PWD/$w:$PWD/../../prebuilts/clang/ohos/linux-x86_64/llvm/bin:$PATH"
base=../../device/qemu/common/virt_full/hardware/display/src/display_gralloc
lib=libdisplay_buffer_vendor.z.so
baseline=p0-core02/allocator
echo "89272d5ec77e40efe7787843cdd6677db9abc07004253dce5e1ef65d057db3aa  $baseline/$lib" | sha256sum -c -
for variant in control candidate; do
    d=$w/$variant
    mkdir "$d"
    cp "$base"/{display_gralloc_gbm,hi_gbm}.cpp "$d/"
    (
        cd "$d"
        echo "ec2d5404688e38779580462fcfc518708e9b213b54844f0e0df21b3ceaef6ae2  display_gralloc_gbm.cpp" | sha256sum -c -
        echo "da7181341de39e8fa7bb8e81d212ea35a1719d4b518a4b6db53e953f67d6ba73  hi_gbm.cpp" | sha256sum -c -
        patch -F0 -f display_gralloc_gbm.cpp "$src/display_gralloc_gbm.cpp.patch"
        echo "f284e5c89f57088ee4f6937f3d72243e5baa853e483332ef6c49a8c1dfb4a9da  display_gralloc_gbm.cpp" | sha256sum -c -
        if [[ $variant == candidate ]]; then patch -p1 -F0 -f < "$src/linear.patch"; fi
    )
    gbm=$base/hi_gbm.cpp
    alloc=$baseline/display_gralloc_gbm.cpp
    if [[ $variant == candidate ]]; then
        gbm=$d/hi_gbm.cpp
        alloc=$d/display_gralloc_gbm.cpp
    else
        cmp "$alloc" "$d/display_gralloc_gbm.cpp"
    fi
    for name in trial one; do
        sed -e "s|@WORK@|$d|g" -e "s|@ROOT@|$w|g" -e "s|$base/hi_gbm.cpp|$gbm|g" -e "s|$d/display_gralloc_gbm.cpp|$alloc|g" \
            "$src/$name.ninja.in" >"$d/$name.ninja"
    done
    ../../prebuilts/build-tools/linux-x86/bin/ninja -f "$d/trial.ninja" -j2
    llvm-nm -D --defined-only "$d/$lib" |cut -c18- |sort >"$d/exports"
    sha256sum "$d/$lib"
done
cmp "$w/control/exports" "$w/candidate/exports"
cmp "$baseline/$lib" "$w/control/$lib"
