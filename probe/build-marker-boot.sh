#!/bin/bash
# Lane B / T2-probe: build the WORKING source-kernel marker boot image (E13).
#
# Method (proven on Pixel 7 panther, slot a):
#   Repack the pantah-stock-03 boot.img kernel with a PLAIN cmdline marker
#   `ohos7_probe=panther-stock-03-<buildid>` and re-add the AVB hash footer,
#   then `fastboot boot` it on a FULLY-STOCK device (init_boot / vendor_kernel_boot
#   / dtbo all stock; nothing persistent flashed). The s03 kernel (6.1.124,
#   epoch-1970 build) prints the marker in "Kernel command line:", stock init
#   loads the stock GKI modules (62 loaded / 11 Unknown-symbol failures, which
#   themselves prove the 6.1.124-vs-6.1.162 kernel/module difference), then the
#   kernel panics (exynos4_timer_resources: unable to determine tick clock rate).
#   The panic preserves console-ramoops; the device auto-boots to stock Android,
#   from which `adb shell cat /sys/fs/pstore/console-ramoops-0` reads the marker
#   + module-load log WITHOUT root.
#
# Root cause of the original "repacked boot marker invisible" (E1-E4 vs E13):
#   (1) unpack_bootimg/mkbootimg STRIP the AVB hash footer; the Pixel bootloader
#       rejects a footer-less `fastboot boot` image. Re-add via avbtool.
#   (2) `androidboot.*` cmdline params are moved by the bootloader into bootconfig
#       (root-only /proc/bootconfig, surfaced as ro.boot.* props), NOT the kernel
#       command line. A PLAIN param (ohos7_probe=...) stays in the kernel cmdline,
#       is printed at boot, and is "passed to user space" (the init_early fstab
#       mechanism). Use a plain param for an observable marker.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"          # worktree root
MAIN="$HERE"                              # main repo (tools + dist)
DIST="$MAIN/out/pantah-stock-03/kernel/stock/dist"
MKBOOTIMG="$MAIN/.build/pantah-stock/tools/mkbootimg/mkbootimg.py"
UNPACK="$MAIN/.build/pantah-stock/tools/mkbootimg/unpack_bootimg.py"
AVBTOOL="$MAIN/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool"
OUT="$HERE/out/probe-images"
BUILDID="$(git -C "$HERE" rev-parse --short HEAD)"
MARKER="ohos7_probe=panther-stock-03-${BUILDID}"
mkdir -p "$OUT"
TMP="$(mktemp -d)"
python3 "$UNPACK" --boot_img "$DIST/boot.img" --out "$TMP" >/dev/null
python3 "$MKBOOTIMG" --header_version 4 --kernel "$TMP/kernel" \
  --cmdline "$MARKER" --os_version 13.0.0 --os_patch_level 2023-06 \
  --output "$OUT/marker-boot.img"
"$AVBTOOL" add_hash_footer --image "$OUT/marker-boot.img" \
  --partition_name boot --partition_size 67108864
rm -rf "$TMP"
echo "marker: $MARKER"
sha256sum "$OUT/marker-boot.img"