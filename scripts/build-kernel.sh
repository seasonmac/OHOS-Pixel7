#!/usr/bin/env bash
set -euo pipefail

port_root="$(cd "$(dirname "$0")/.." && pwd -P)"
source_dir=
build_id=
mode=

while (( $# > 0 )); do
  if (( $# < 2 )); then
    printf 'Missing value for %s\n' "$1" >&2
    exit 2
  fi
  case "$1" in
    --source) source_dir="$2" ;;
    --build-id) build_id="$2" ;;
    --mode) mode="$2" ;;
    *) printf 'Unknown argument: %s\n' "$1" >&2; exit 2 ;;
  esac
  shift 2
done

if [[ ! "$build_id" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
  printf 'Invalid build ID: %s\n' "$build_id" >&2
  exit 2
fi
if [[ "$mode" != stock ]]; then
  printf 'Unsupported mode for the unmodified kernel: %s\n' "$mode" >&2
  exit 2
fi
if [[ ! -d "$source_dir" ]]; then
  printf 'Kernel source directory does not exist: %s\n' "$source_dir" >&2
  exit 2
fi

source_dir="$(cd "$source_dir" && pwd -P)"
if [[ "$source_dir" != "$port_root/.build/"* ]]; then
  printf 'Use an isolated kernel source tree under %s/.build\n' "$port_root" >&2
  exit 2
fi
cd "$source_dir"
exec 9> .repo/ohos7-build.lock
flock -n 9 || { printf 'A build already owns %s\n' "$source_dir" >&2; exit 1; }

snapshot="$(mktemp)"
trap 'rm -f "$snapshot"' EXIT
.repo/repo/repo manifest -r -o "$snapshot"
sed -i 's/[[:blank:]]*$//' "$snapshot"
if ! cmp -s "$snapshot" "$port_root/baselines/pantah-kernel.xml"; then
  printf 'Kernel manifest differs from the locked baseline.\n' >&2
  exit 1
fi
export CHECKOUT_MISMATCH='Kernel project has local changes:'
.repo/repo/repo forall -e -c '
  if ! git diff --quiet || ! git diff --cached --quiet; then
    printf "%s %s\n" "$CHECKOUT_MISMATCH" "$REPO_PATH" >&2
    exit 1
  fi
'

output="$port_root/out/$build_id/kernel/stock"
mkdir -p "$(dirname "$output")"
mkdir "$output"
cp "$snapshot" "$output/manifest.xml"
# The locked GS201 modules were built without SCM suffixes. Explicitly
# select an empty stamp manifest, independent of repo on the caller's PATH.
printf '<manifest/>\n' > "$output/stamp.xml"
export KLEAF_REPO_MANIFEST="$output/stamp.xml"
env -u BUILD_AOSP_KERNEL -u BUILD_STAGING_KERNEL \
  ./build_pantah.sh --kernel_package=@//aosp \
    --//build/kernel/kleaf:use_prebuilt_gki=false --use_signed_prebuilts=false \
    --download_prebuilt_gki_fips140=false -- --dist_dir="$output/dist" 9>&- \
  2>&1 | tee "$output/build.log"
test -s "$output/dist/boot.img"

(cd "$output/dist" && sha256sum boot.img initramfs.img vendor_kernel_boot.img dtbo.img \
    system_dlkm.img vendor_dlkm.img > boot-artifacts.sha256)
