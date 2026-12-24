#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
compiler=${GLSLC:-"$ndk/shader-tools/darwin-x86_64/glslc"}
out=${1:?absolute temporary HAP module directory}
if [[ ${VK_SOAK:-0} == 1 ]]; then
  [[ ${SCAN_IDS:-0} == 1 ]] || exit 2
  sed -i '' '/stage.loadContent(this.page/i\
    if (this.page === "pages/Present") { stage.getMainWindowSync().setWindowKeepScreenOn(true) }
' "$out/src/main/ets/EntryAbility.ets"
fi
mkdir -p "$out/libs/arm64-v8a"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{vert,frag}.inc; rmdir "$tmp"' EXIT
for shader in vert frag; do
  if [[ -n ${SHADER_DIR:-} ]]; then
    cp "$SHADER_DIR/$shader.inc" "$tmp/$shader.inc"
  else
    "$compiler" -mfmt=c "quad.$shader" -o "$tmp/$shader.inc"
  fi
done
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
  -DVK_SOAK="${VK_SOAK:-0}" -DMIN_IMAGES="${MIN_IMAGES:-0}" -DSCAN_IDS="${SCAN_IDS:-0}" -std=c11 -D_GNU_SOURCE -shared -fPIC -O2 -I"$tmp" -Wall -Wextra -Werror -Wl,-z,defs \
  present.c -lvulkan -lnative_vsync -lace_ndk.z -lace_napi.z -lhilog_ndk.z -o "$out/libs/arm64-v8a/libpresent.so"
