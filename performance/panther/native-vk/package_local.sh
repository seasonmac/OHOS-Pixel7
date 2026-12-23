#!/usr/bin/env bash
# Run on the Mac against a private copy of the matching incremental build.
set -euo pipefail
export LC_ALL=C COPYFILE_DISABLE=1
src=$(cd "$(dirname "$0")" && pwd)
: "${OBJECTS:?isolated OHOS compilation output}" "${SDK:?OHOS native SDK}" "${MALI:?pinned vendor driver}" "${CXX_SO:?OHOS libc++.so}"
etc=$(cd "${PANTHER_ETC:?path to original system/etc containing init/graphic.cfg and ueventd.config}" && pwd)
work=$(mktemp -d "$PWD/panther-vk.XXXXXXXX")
for file in native.o libskia_canvaskit.z.so librender_service.z.so libEGL.so libdisplay_buffer_vendor.z.so;do
  cp "$OBJECTS/$file" "$work/$file"
done
cp "$MALI" "$work/mali.so"
cp "$CXX_SO" "$work/libc++.so"
cd "$work"
python3 "$src/adapt.py"
cc=("$SDK/llvm/bin/clang" --target=aarch64-linux-ohos "--sysroot=$SDK/sysroot" -O2)
"${cc[@]}" -fPIC -shared -Wl,-soname,libpanther_abi.so -o libpanther_abi.so "$src/abi.c" -ldl -lm -lnative_window -lnative_buffer -lhilog_ndk.z
"${cc[@]}" "$src/gan/probe.c" -o probe
"${cc[@]}" "$src/gan/async_probe.c" -o async_probe -ldl
"${cc[@]}" "$src/gan/video_probe.c" -o video_probe -ldl
"${cc[@]}" -fPIC -shared -Wl,-z,defs,--allow-shlib-undefined,-soname,libpanther_vk.so -o libpanther_vk.so "$src/gan/driver.c" native.o libskia_canvaskit.z.so libc++.so -lvulkan
egl=$(SDK="$SDK" MALI_OHOS="$work/libpanther_mali.so" bash "$src/egl/build.sh")
icd=$(SDK="$SDK" bash "$src/vkloader/build.sh")
cp "$egl/libpanther_egl.so" "$icd/libpanther_icd.so" "$icd/panther.json" .
python3 "$src/permissions.py" "$etc" "$work/access"
cp access/ueventd.config access/init/graphic.cfg .
while read -r expected path; do
  name=${path##*/}
  test -f "$name"
  mkdir -p "rootfs${path%/*}"
  cp "$name" "rootfs$path"
  shasum -a256 "rootfs$path" >>SHA256SUMS
done < "$src/tested.sha256"
shasum -a256 -c SHA256SUMS
echo "$work"
