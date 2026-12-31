#!/bin/bash
set -euo pipefail
export LC_ALL=C
sdk=${ANDROID_HOME:-"$HOME/Library/Android/sdk"}
ndk=${ANDROID_NDK_HOME:-"$sdk/ndk/30.0.16248370"}
bin="$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin"
dir=${1:?private CP2A mapper directory}
img=${VENDOR_IMG:-out/p2-meta/images/vendor.img}
impl=android.hardware.graphics.allocator-aidl-impl.so
(
    cd "$dir"
    shasum -a 256 -c - <<'HASH'
fbc08efcd7f9614c50fb13868ade6f709f249fca007fcb684ad950a78733c271  android.hardware.graphics.allocator-aidl-impl.so
65bc9c50ed597295452d0f531019eae9839d3283a3d549b5f070e25eb55b8aff  mapper.pixel.so
e33ddf1e83da685304442a2eb16e93cd99c6da96225b6b72bdb3ab9792d50fe6  arm.graphics-V1-ndk.so
HASH
)
tmp=$(mktemp -d)
trap 'rm -f "$tmp/libc++.so"; rmdir "$tmp"' EXIT
"${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}" -R "dump /panther/libc++.so $tmp/libc++.so" "$img"
extra=()
if [[ ${HWL_CONFIGURE:-0} == 1 ]]; then
    extra=("$(dirname "$0")/hwl_power.cpp" "$dir/../stage/android.hardware.power-V1-ndk.so"
           "$dir/../stage/pixel-power-ext-V1-ndk.so")
fi
if [[ ${HWL_KIT_STREAM:-0} == 1 ]]; then
    [[ ${HWL_PREVIEW:-0} == 1 && ${HWL_CONFIGURE:-0} == 1 && ${HWL_KIT_CP2A:-0} == 1 && ${HWL_FRAME:-0} == 0 ]]
    extra+=(-DHWL_KIT_STREAM)
fi
if [[ ${HWL_KIT_CP2A:-0} == 1 ]]; then
    extra+=(-DHWL_KIT_CP2A)
fi
if [[ ${HWL_FRAME:-0} == 1 || ${HWL_PREVIEW:-0} == 1 ]]; then
    extra+=("$(dirname "$0")/hwl_frame.cpp")
fi
"$bin/aarch64-linux-android35-clang++" -std=c++17 -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti \
    -isystem "$sdk/platforms/android-35/optional/libbinder_ndk_cpp" -fPIC -shared -nostdlib++ \
    -Wl,-z,defs "$(dirname "$0")/hwl_allocator.cpp" "$dir/$impl" ${extra[@]+"${extra[@]}"} "$tmp/libc++.so" -lbinder_ndk -ldl \
    -o "$dir/hwl-allocator.so"
if [[ ${HWL_COMPILER:-0} == 1 ]]; then
    compiler="$dir/../compiler"
    (
        cd "$compiler"
        shasum -a 256 -c - <<'HASH'
04ff000a6c063661658f497ed1f40d3258fa203f3ce33301bd5eb9b18e478680  com.google.edgetpu_vendor_service-V2-ndk.so
a302ab50ea03acc3ad9f7df624360669537c8bcf188bf186abe48cf3c5521c2f  libedgetpu_tflite_compiler.so
HASH
    )
    "$bin/aarch64-linux-android35-clang++" -std=c++17 -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti \
        -isystem "$sdk/platforms/android-35/optional/libbinder_ndk_cpp" -fPIC -shared -nostdlib++ \
        -Wl,-z,defs "$(dirname "$0")/hwl_compiler.cpp" "$compiler/com.google.edgetpu_vendor_service-V2-ndk.so" \
        "$compiler/libedgetpu_tflite_compiler.so" "$tmp/libc++.so" -lbinder_ndk -o "$compiler/hwl-compiler.so"
fi
