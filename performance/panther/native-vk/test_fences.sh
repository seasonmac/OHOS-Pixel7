#!/usr/bin/env bash
# Local build only. Use a private device test directory for the resulting files.
set -euo pipefail
: "${SDK:?native SDK}" "${MALI_OHOS:?path to adapted libpanther_mali.so}"
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d "$PWD/fences.XXXXXXXX")
cc=("$SDK/llvm/bin/clang" --target=aarch64-linux-ohos "--sysroot=$SDK/sysroot" -O2)
image=(-limage_receiver -lohimage -lnative_window -lnative_buffer)
"${cc[@]}" -DTRACE_FENCE -fPIC -shared -Wl,-soname,libpanther_egl.so,--allow-shlib-undefined \
  -o "$work/libpanther_egl.so" "$src/egl/impl.c" "$MALI_OHOS" -lnative_window -ldl
"${cc[@]}" -DPANTHER_TEST_FRAMES=256 -o "$work/window" "$src/egl/window.c" \
  "${image[@]}" -limage_common -lEGL -lGLESv3
"${cc[@]}" -DPANTHER_TEST_FRAMES=256 -DDIRECT -DWSI -o "$work/direct" \
  "$src/vkloader/enum.c" "$src/vkloader/icd.c" -lvulkan "${image[@]}" -ldl
echo "$work"
