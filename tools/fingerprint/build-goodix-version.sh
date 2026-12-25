#!/bin/bash
set -euo pipefail
inputs=${1:?CP3A private directory}
output=${2:?new probe file}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
bin=$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin
test "$(LC_ALL=C shasum -a256 "$inputs/libgf_hal.so" |cut -d' ' -f1)" = 1599b83c73859616b40fed2b4288be1259968b362b1ab06577d74358b6dcebc8
"$bin/aarch64-linux-android35-clang++" -std=c++17 -O2 -fPIC -fno-exceptions -fno-rtti \
    -Wall -Wextra -Werror -Wno-unused-private-field -nostdlib++ -Wl,-z,now,-z,relro \
    "$(dirname "$0")/goodix_version.cpp" "$inputs/libgf_hal.so" "$inputs/libc++.so" -o "$output"
# Restrict the probe to the reviewed vendor ABI. No raw command interface.
imports=$("$bin/llvm-nm" -D --undefined-only "$output" |awk '$NF ~ /^_ZN6goodix/ {print $NF}' | LC_ALL=C sort)
test "$imports" = "$(cat <<'SYMBOLS'
_ZN6goodix10HalContext10mTaVersionE
_ZN6goodix10HalContext12getTaVersionEv
_ZN6goodix10HalContextC1Ev
_ZN6goodix10HalContextD1Ev
_ZN6goodix6Device15controlSpiClockEh
_ZN6goodix6Device4openEv
_ZN6goodix6DeviceC1EPNS_10HalContextE
_ZN6goodix7CaEntry8startTapEb
_ZN6goodix7CaEntryC1Ev
SYMBOLS
)"
"$bin/llvm-readelf" -d "$output" |grep NEEDED
LC_ALL=C shasum -a256 "$output"
