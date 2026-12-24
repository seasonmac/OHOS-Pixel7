#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?USB serial}
out=${2:?new directory}
mkdir "$out"
src=ports/phone/haptic
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
patch -s -F0 -f -o "$out/adapter.cpp" "$src/panther.cpp" "$src/presets.patch"
# Replace the HDF include and remove override qualifiers in the standalone build.
sed -e '/^#include "ivibrator_interface_vdi.h"/d' -e 's/ override//g' -e '$a\
}' "$out/adapter.cpp" > "$out/standalone.inc"
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -Wall -Wextra -Werror -O2 -I"$out" -I"$src" tools/haptic/presets.cpp -o "$out/presets"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/haptic.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/haptic\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/presets; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/presets" "$dir/presets"
phone "sha256sum $dir/presets" |grep -F "$(LC_ALL=C shasum -a 256 "$out/presets"|cut -d' ' -f1)"
phone "cd $dir && chmod 700 presets && ./presets; echo rc=\$?"|tee "$out/result.log"
grep -qx PASS "$out/result.log"
grep -qx rc=0 "$out/result.log"
