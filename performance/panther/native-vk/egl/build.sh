#!/usr/bin/env bash
set -euo pipefail
: "${SDK:?OHOS native SDK}" "${MALI_OHOS:?adapted libpanther_mali.so}"
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d "$PWD/egl.XXXXXXXX")
cc=("$SDK/llvm/bin/clang" --target=aarch64-linux-ohos "--sysroot=$SDK/sysroot" -O2)
"${cc[@]}" -shared -fPIC -o "$work/libpanther_egl.so" -Wl,-soname,libpanther_egl.so,--allow-shlib-undefined "$src/impl.c" "$MALI_OHOS" -lnative_window -ldl -lhilog_ndk.z
"${cc[@]}" -o "$work/sysgl" "$src/test.c" -lEGL -lGLESv3 -ldl
"${cc[@]}" -o "$work/window" "$src/window.c" -limage_receiver -limage_common -lohimage -lnative_window -lnative_buffer -lEGL -lGLESv3 -ldl
"${cc[@]}" -DPANTHER_TEST_FRAMES=320 -o "$work/stresswin" "$src/window.c" -limage_receiver -limage_common -lohimage -lnative_window -lnative_buffer -lEGL -lGLESv3 -ldl
"${cc[@]}" -DRESIZE_TEST -o "$work/resize" "$src/window.c" -limage_receiver -limage_common -lohimage -lnative_window -lnative_buffer -lEGL -lGLESv3 -ldl
"${cc[@]}" -DRESIZE_TEST -DLATE_RESIZE -o "$work/late" "$src/window.c" -limage_receiver -limage_common -lohimage -lnative_window -lnative_buffer -lEGL -lGLESv3 -ldl
"${cc[@]}" -o "$work/webgl" "$src/webgl.c"
echo "$work"
