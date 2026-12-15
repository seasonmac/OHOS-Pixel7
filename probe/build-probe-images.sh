#!/bin/bash
# Lane B / T2-probe: assemble Pixel 7 probe images with AVB hash footers.
# Root cause found in E1-E4: Pixel bootloader refuses `fastboot boot` images
# without an AVB hash footer (returns to fastboot); unpack_bootimg/mkbootimg
# strip the footer, so repacked images must get one re-added via avbtool.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
MAIN="$HERE"
DIST="$MAIN/out/pantah-stock-03/kernel/stock/dist"
MKBOOTIMG="$MAIN/.build/pantah-stock/tools/mkbootimg/mkbootimg.py"
AVBTOOL="$MAIN/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool"
OUT="$HERE/out/probe-images"
RAMDISK="$HERE/out/arm64-ramdisk-probe/probe-ramdisk.cpio.gz"
mkdir -p "$OUT"

# E6: source kernel + probe ramdisk inside boot.img (tests whether fastboot
# boot honors a v4 boot.img ramdisk).
python3 "$MKBOOTIMG" --header_version 4 \
  --kernel "$DIST/Image.lz4" \
  --ramdisk "$RAMDISK" \
  --os_version 13.0.0 --os_patch_level 2023-06 \
  --cmdline "" \
  --output "$OUT/e6-boot-probe-ramdisk.img"
"$AVBTOOL" add_hash_footer --image "$OUT/e6-boot-probe-ramdisk.img" \
  --partition_name boot --partition_size 67108864

# E7 fallback: probe init_boot (flashed to init_boot_a) + stock s03 boot.img.
python3 "$MKBOOTIMG" --header_version 4 \
  --ramdisk "$RAMDISK" \
  --os_version 17.0.0 --os_patch_level 2026-10 \
  --output "$OUT/probe-init_boot.img"
"$AVBTOOL" add_hash_footer --image "$OUT/probe-init_boot.img" \
  --partition_name init_boot --partition_size 8388608

# s03 vendor_kernel_boot + footer (flashed to vendor_kernel_boot_a).
cp "$DIST/vendor_kernel_boot.img" "$OUT/probe-vendor_kernel_boot.img"
"$AVBTOOL" add_hash_footer --image "$OUT/probe-vendor_kernel_boot.img" \
  --partition_name vendor_kernel_boot --partition_size 67108864

# Plain s03 boot.img copy for E7 (already carries its own AVB footer).
cp "$DIST/boot.img" "$OUT/s03-boot.img"

sha256sum "$OUT"/*.img > "$OUT/SHA256SUMS"
cat "$OUT/SHA256SUMS"