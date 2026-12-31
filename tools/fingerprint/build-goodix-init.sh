#!/bin/bash
set -euo pipefail
inputs=${1:?CP3A private directory}
output=${2:?work directory}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
bin=$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin
test "$(LC_ALL=C shasum -a256 "$inputs/libgf_hal.so" |cut -d' ' -f1)" = 1599b83c73859616b40fed2b4288be1259968b362b1ab06577d74358b6dcebc8
flags=(-O2 -fPIC -Wall -Wextra -Werror -Wl,-z,now,-z,relro,-z,defs)
"$bin/aarch64-linux-android35-clang" "${flags[@]}" -shared "$(dirname "$0")/absent_binder.c" -o "$output/absent-binder.so"
"$bin/aarch64-linux-android35-clang++" "${flags[@]}" -std=c++17 -fno-exceptions -fno-rtti -nostdlib++ \
    "$(dirname "$0")/goodix_init.cpp" "$inputs/libgf_hal.so" "$inputs/libc++.so" -o "$output/goodix-init"
imports=$("$bin/llvm-nm" -D --undefined-only "$output/goodix-init" |awk '$NF ~ /^_Z(N6goodix|TVN6goodix)/ {print $NF}' | LC_ALL=C sort)
test "$imports" = "$(cat <<'SYMBOLS'
_ZN6goodix10HalContext11mHalVersionE
_ZN6goodix13HalContextExt4initEv
_ZN6goodix13HalContextExtC1Ev
_ZN6goodix13HalContextExtD1Ev
_ZN6goodix14getDisplayTypeEv
_ZN6goodix6Sensor15isSensorUIReadyEv
_ZN6goodix6Thread4joinEv
_ZN6goodix6Thread9isRunningEv
_ZTVN6goodix16CustomizedSensorE
SYMBOLS
)"
LC_ALL=C shasum -a256 "$output/goodix-init" "$output/absent-binder.so"
