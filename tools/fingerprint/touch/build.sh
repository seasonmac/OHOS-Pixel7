#!/bin/bash
set -euo pipefail
export LC_ALL=C
root=${1:?CP3A inputs}
work=${2:?new build directory}
module=${3:-out/cp2a/fth/fps_touch_handler.ko}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir "$work"
python3 -B -m tools.fingerprint.touch.profile "$root" "$module" "$work/fth_profile.h" >"$work/profile.json"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -D_GNU_SOURCE \
    -O2 -Wall -Wextra -Werror -I"$work" tools/fingerprint/touch/version.c \
    -Wl,-z,now,-z,defs,-z,relro -o "$work/fth-version"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -D_GNU_SOURCE \
    -O2 -Wall -Wextra -Werror -I"$work" -DFTH_STATUS_ONLY tools/fingerprint/touch/version.c \
    -Wl,-z,now,-z,defs,-z,relro -o "$work/fth-status"
cat "$work/profile.json"
shasum -a256 "$work/fth-version" "$work/fth-status"
