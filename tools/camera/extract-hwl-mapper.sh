#!/bin/bash
# Input is the vendor.img extracted from the verified CP2A factory archive.
set -euo pipefail
umask 077
export LC_ALL=C
image=${1:?CP2A vendor.img}
dest=${2:?private mapper directory}
mkdir -p "$dest"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/mapper.pixel.so" "$tmp/android.hardware.graphics.allocator-aidl-impl.so" "$tmp/arm.graphics-V1-ndk.so"; rmdir "$tmp"' EXIT
for lib in hw/mapper.pixel.so hw/android.hardware.graphics.allocator-aidl-impl.so arm.graphics-V1-ndk.so; do
    "${DEBUGFS:-debugfs}" -R "dump /lib64/$lib $tmp/${lib##*/}" "$image"
done
(
    cd "$tmp"
    shasum -a 256 -c -
) <<'HASH'
fbc08efcd7f9614c50fb13868ade6f709f249fca007fcb684ad950a78733c271  android.hardware.graphics.allocator-aidl-impl.so
65bc9c50ed597295452d0f531019eae9839d3283a3d549b5f070e25eb55b8aff  mapper.pixel.so
e33ddf1e83da685304442a2eb16e93cd99c6da96225b6b72bdb3ab9792d50fe6  arm.graphics-V1-ndk.so
HASH
cp "$tmp"/*.so "$dest/"
