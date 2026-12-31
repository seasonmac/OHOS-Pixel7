#!/usr/bin/env bash
# Offline 6.1.162 boot + rfkill pair. Never mix into a Kleaf-only bundle.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
artifacts=$(realpath "${1:?Usage: package-phone-boot.sh ARTIFACTS SUPER_GEOMETRY OUTPUT}")
geometry=$(realpath "${2:?Missing geometry}")
out=${3:?Missing output}
[[ ! -e "$out" && ! -L "$out" ]] || exit 2
(cd "$artifacts" && sha256sum -c SHA256SUMS)
echo "ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312  $artifacts/Module.symvers" | sha256sum -c -
tools="$root/.build/pantah-stock"
avb="$tools/prebuilts/kernel-build-tools/linux-x86/bin/avbtool"
geo=$(python3 - "$geometry" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
parts = []
for name in ("system_a", "vendor_a", "system_dlkm_a", "vendor_dlkm_a"):
    extent, = data["geometry"][name]["extents"]
    start, count = extent["offset"], extent["length"]
    if not all(type(i) is int and i > 0 for i in (start, count)):
        sys.exit("Invalid extents")
    parts.append(f"ohos.super.{name}={start},{count}")
cmdline = " ".join(parts)
if data["cmdline_fragment"] != cmdline:
    sys.exit("Geometry and cmdline disagree")
print(cmdline)
PY
)
cmd="earlycon=exynos4210,mmio32,0x10A00000 console=ttySAC0,115200n8"
cmd+=" ohos.required_mount.system=/dev/block/by-name/system_a@/usr@ext4@ro,barrier=1@wait,required"
cmd+=" ohos.required_mount.vendor=/dev/block/by-name/vendor_a@/vendor@ext4@ro,barrier=1@wait,required"
cmd+=" hardware=panther default_boot_device=14700000.ufs bootslots=2 currentslot=1"
cmd+=" $geo enforcing=0 fw_devlink=permissive"
tmp=$(mktemp -d "$(dirname "$out")/phone.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
python3 "$tools/tools/mkbootimg/mkbootimg.py" --header_version 4 \
  --kernel "$artifacts/Image.lz4" --cmdline "$cmd" --output "$tmp/boot.img"
"$avb" add_hash_footer --image "$tmp/boot.img" --partition_name boot --partition_size 67108864
"$avb" verify_image --image "$tmp/boot.img"
cp "$artifacts/rfkill.ko" "$tmp/"
cp "$geometry" "$tmp/super-geometry.json"
(cd "$tmp" && sha256sum boot.img rfkill.ko super-geometry.json > SHA256SUMS)
mv -T "$tmp" "$out"
