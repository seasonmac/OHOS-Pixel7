#!/bin/bash
# Build the installed control and patched worker without modifying pinned inputs.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
work=$(mktemp -d "${TMPDIR:-/tmp}/panther-usf.XXXXXXXX")
echo "$work"
"${CXX:-c++}" -std=c++17 -Wall -Wextra -Werror test_stop.cpp -o "$work/test_stop"
"$work/test_stop"
ndk=${ANDROID_NDK_HOME:-$HOME/Library/Android/sdk/ndk/30.0.16248370}
compiler="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android35-clang++"
build_worker() {
    "$compiler" -static-libstdc++ -std=c++17 -O2 -fno-rtti -fno-exceptions -Wall -Werror \
        -Wl,--build-id=sha1 -s "$1" -ldl -o "$2"
}
build_worker bridge.cpp "$work/control"
expected=$(awk '$2=="bin/panther_usf/bridge" {print $1}' ../../baselines/panther-usf.sha256)
echo "$expected  $work/control" | shasum -a 256 -c -
cp bridge.cpp stop_sampling.h "$work/"
patch -s -F0 -d "$work" -p1 <stop-recovery.patch
build_worker "$work/bridge.cpp" "$work/bridge"
if cmp -s "$work/control" "$work/bridge"; then exit 1; fi
shasum -a 256 "$work/bridge"
if [[ ${1:-} == optical ]]; then
    patch -s -F0 -d "$work" -p1 <optical.patch
    build_worker "$work/bridge.cpp" "$work/optical-bridge"
    shasum -a 256 "$work/optical-bridge"
fi
