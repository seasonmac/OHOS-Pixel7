#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd -P)"
source_dir="$root/../openharmony-7.0"
id="panther-$(date -u +%Y%m%d-%H%M%S)-$$"
flags=()
all=0
if (( $# == 0 )); then all=1; fi
kid=
export PATH="$HOME/bin:$PATH"
die() { echo "$*" >&2; exit 2; }
while (($#)); do
  case "$1" in
    --source) source_dir=${2:?}; shift 2 ;;
    --build-id) id=${2:?}; shift 2 ;;
    --all) all=1; shift ;;
    --kernel-id) kid=${2:?}; shift 2 ;;
    --gn-only) flags+=(--gn-only); shift ;;
    -h|--help)
      echo "Usage: ./build.sh [--source ../openharmony-7.0] [--build-id ID] [--gn-only | --all [--kernel-id ID]]"
      echo "No arguments: --all. Supply PANTHER_BOOT_INPUT or PANTHER_MODULES. See README.md."
      exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
done
[[ $id =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || die "Invalid build ID: $id"
[[ -d "$source_dir/.repo" && ! -L "$source_dir/.repo" && -f "$source_dir/build.sh" ]] || die "Invalid OpenHarmony tree: $source_dir"
source_dir=$(cd "$source_dir" && pwd -P)
[[ "$root/" != "$source_dir/"* ]] || die "Port must be outside the source tree"
[[ ! -L "$root/.build" && ! -L "$root/.build/openharmony" ]] || die "Invalid isolation directory"
for var in PANTHER_BOOT_INPUT PANTHER_MODULES LIBTINFO5; do
  if [[ -n ${!var:-} && ${!var} != /* ]]; then export "$var=$PWD/${!var}"; fi
done
cd "$root"
mkdir -p .build
exec 8>.build/prepare.lock
flock -n 8 || die "Another build is running"
if (( all )); then
  (( ${#flags[@]} == 0 )) || die "Cannot combine --all with --gn-only"
  [[ -z "$kid" || $kid =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || die "Invalid kernel build ID"
  if [[ ! -d ${PANTHER_MODULES:-.build/inputs/modules} && ! -s ${PANTHER_BOOT_INPUT:-.build/inputs/vendor_kernel_boot.img} ]]; then
    die "Set PANTHER_BOOT_INPUT to the panther factory ZIP or vendor_kernel_boot.img, or supply PANTHER_MODULES"
  fi
  scripts/fetch-deps.sh
  export UV_FIND_LINKS="$root/.build/wheels"
  export UV_NO_INDEX=1
  if [[ -z "$kid" ]]; then
    kid=$id
    scripts/build-kernel.sh --source .build/pantah-stock --mode stock --build-id "$kid" 8>&-
  fi
  if [[ ! -d ${PANTHER_MODULES:-.build/inputs/modules} ]]; then
    export PATH="$root/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin:$PATH"
    scripts/import-modules.py --dest "${PANTHER_MODULES:-.build/inputs/modules}" \
      "${PANTHER_BOOT_INPUT:-.build/inputs/vendor_kernel_boot.img}" "out/$kid/kernel/stock/dist"
  fi
elif [[ -n $kid ]]; then
  die "--kernel-id requires --all"
fi
if (( all )); then
  export PANTHER_USF_KERNEL="$root/out/$kid/kernel/stock/dist"
fi
export PANTHER_MODULES
PANTHER_MODULES=${PANTHER_MODULES:-$root/.build/inputs/modules}
[[ -d "$PANTHER_MODULES" ]] && (cd "$PANTHER_MODULES" && sha256sum --quiet -c "$root/baselines/modules.sha256") || die "Check kernel modules in PANTHER_MODULES"
PANTHER_MODULES=$(realpath "$PANTHER_MODULES")
lib=${LIBTINFO5:-$root/.build/inputs/libtinfo.so.5}
[[ -s "$lib" ]] || die "Set LIBTINFO5 to the x86_64 libtinfo.so.5 file"
export LIBTINFO5
LIBTINFO5=$(realpath "$lib")
tree=.build/openharmony
if [[ ! -e $tree ]]; then
  tmp=$(mktemp -d .build/prepare.XXXXXXXX)
  rsync -a --exclude=/out/ --exclude="/*.log*" --exclude=__pycache__/ "$source_dir/" "$tmp/"
  printf '%s\n' "$source_dir" > "$tmp/.repo/ohos7-origin"
  mv -T "$tmp" "$tree"
fi
[[ ! -L $tree/.repo && -f $tree/.repo/ohos7-origin && $(cat "$tree/.repo/ohos7-origin") == "$source_dir" ]] ||
  die "Isolated copy belongs to another source. Move .build/openharmony aside first."
echo "Build ID: $id"
scripts/build-ohos.sh --source "$tree" --build-id "$id" "${flags[@]}"
if (( all )); then
  scripts/package-panther.sh "$id" "$kid"
fi
