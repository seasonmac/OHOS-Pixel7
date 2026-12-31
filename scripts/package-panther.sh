#!/usr/bin/env bash
# Package only artifacts from completed, identified builds. No device access.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$root"
id=${1:?Usage: package-panther.sh OHOS_ID KERNEL_ID}
kid=${2:?Missing kernel build ID}
for n in "$id" "$kid"; do [[ "$n" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || exit 2; done
base="$root/out/$id"
oh="$root/.build/openharmony/out/panther/packages/phone/images"
dist="$root/out/$kid/kernel/stock/dist"
[[ ! -e $base/images && ! -L $base/images ]] || { echo "images already exist" >&2; exit 1; }
cmp "$base/openharmony/manifest.xml" baselines/openharmony.xml
cmp "$root/out/$kid/kernel/stock/manifest.xml" baselines/pantah-kernel.xml
(cd "$oh" && sha256sum -c "$base/openharmony/images.sha256")
(cd "$dist" && sha256sum -c boot-artifacts.sha256)
tmp=$(mktemp -d "$base/pack.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/inputs"
for file in system.img vendor.img; do ln "$oh/$file" "$tmp/inputs/"; done
for file in system_dlkm.img vendor_dlkm.img; do ln "$dist/$file" "$tmp/inputs/"; done
scripts/assemble-super.sh --bundle-dir "$tmp/inputs" --out-dir "$tmp/super"
python3 - "$id" "$kid" "$tmp/layout.json" <<'PY'
import json, sys
from pathlib import Path
layout = json.loads(Path("layouts/panther.json").read_text())
layout.update(ohos_build_id=sys.argv[1], kernel_build_id=sys.argv[2])
Path(sys.argv[3]).write_text(json.dumps(layout, indent=2))
PY
scripts/pack-images.sh --build-id "$id" --kernel-dist "$dist" \
  --layout "$tmp/layout.json" --ohos-dir "$oh" --ohos-build-id "$id" \
  --ohos-sha256 "$base/openharmony/images.sha256" --out-root "$tmp/pack" \
  --super-geometry "$tmp/super/super-geometry.json" \
  --provisional "6.1.124 development build, not the running phone's 6.1.162 firmware. Do not flash."
bundle="$tmp/pack/$id/bundle"
mv "$tmp/super/"{super.img,super-geometry.json} "$bundle/"
python3 scripts/check-bundle.py --bundle "$bundle/bundle.json"
avb=${AVBTOOL:-"$root/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool"}
for image in boot init_boot vbmeta; do
  "$avb" verify_image --image "$bundle/$image.img"
done
python3 scripts/verify-images.py "$bundle"
(cd "$bundle" && sha256sum *.img *.json metadata/* > SHA256SUMS && sha256sum -c SHA256SUMS)
mv -T "$bundle" "$base/images"
echo "Verified development images: $base/images"
