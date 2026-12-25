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
[[ ${GRAY_RAMP:-0} =~ ^[01]$ ]] || exit 2
audio=()
if [[ ${AV_CLOCK:-0} == 1 ]]; then
  [[ ${SCAN_IDS:-0} == 1 && ${VK_SOAK:-0} == 0 && ${AUDIO_DELAY_FRAMES:-0} =~ ^[0-6]$ ]] || exit 2
  [[ ${AUDIO_OVERLAP:-1} =~ ^[01]$ && ${MIN_IMAGES:-0} == 0 ]] || exit 2
  [[ ${AUDIO_ASYNC:-0} =~ ^[01]$ ]] || exit 2
  audio=(-DAV_CLOCK=1 -DAUDIO_ASYNC="${AUDIO_ASYNC:-0}" -DAUDIO_OVERLAP="${AUDIO_OVERLAP:-1}" -DAUDIO_DELAY_FRAMES="${AUDIO_DELAY_FRAMES:-0}" -lohaudio)
fi
mkdir -p "$out/libs/arm64-v8a"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{vert,frag}.inc "$tmp/hdr.o"; rmdir "$tmp"' EXIT
hdr=()
if [[ ${PACE_PROBE:-0} == 1 ]]; then
  [[ ( ${HDR_PROBE:-0} == 1 || ${GRAY_RAMP:-0} == 1 ) && ${AV_CLOCK:-0} == 0 &&
     ${MIN_IMAGES:-0} == 0 && ${SCAN_IDS:-0} == 0 && ${VK_SOAK:-0} == 0 ]] || exit 2
  hdr=(-DPACE_PROBE=1)
fi
if [[ ${HDR_PROBE:-0} == 1 ]]; then
  [[ ${SCAN_IDS:-0} == 0 && ${GRAY_RAMP:-0} == 0 && ${VK_SOAK:-0} == 0 ]] || exit 2
  "$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -O2 -fPIC -std=c++17 -Wall -Wextra -Werror -c hdr_buffer.cpp -o "$tmp/hdr.o"
  hdr+=(-DHDR_PROBE=1 "$tmp/hdr.o" -lnative_window -lnative_buffer -lc++_static -lc++abi)
fi
for shader in vert frag; do
  if [[ -n ${SHADER_DIR:-} ]]; then
    cp "$SHADER_DIR/$shader.inc" "$tmp/$shader.inc"
  else
    "$compiler" -mfmt=c "quad.$shader" -o "$tmp/$shader.inc"
  fi
done
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
  -DGRAY_RAMP="${GRAY_RAMP:-0}" -DVK_SOAK="${VK_SOAK:-0}" -DMIN_IMAGES="${MIN_IMAGES:-0}" -DSCAN_IDS="${SCAN_IDS:-0}" -std=c11 -D_GNU_SOURCE -shared -fPIC -O2 -I"$tmp" -Wall -Wextra -Werror -Wl,-z,defs \
  present.c ${audio[@]+"${audio[@]}"} ${hdr[@]+"${hdr[@]}"} -lvulkan -lnative_vsync -lace_ndk.z -lace_napi.z -lhilog_ndk.z -o "$out/libs/arm64-v8a/libpresent.so"
