#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd -P)"
source_dir="$root/../openharmony-7.0"
id="panther-$(date -u +%Y%m%d-%H%M%S)-$$"
flags=()
die() { echo "$*" >&2; exit 2; }
while (($#)); do
  case "$1" in
    --source) source_dir=${2:?}; shift 2 ;;
    --build-id) id=${2:?}; shift 2 ;;
    --gn-only) flags+=(--gn-only); shift ;;
    -h|--help)
      echo "Usage: ./build.sh [--source ../openharmony-7.0] [--build-id ID] [--gn-only]"
      echo "Inputs: PANTHER_MODULES (directory), LIBTINFO5 (file). See README.md."
      exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
done
[[ $id =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || die "Invalid build ID: $id"
[[ -d "$source_dir/.repo" && ! -L "$source_dir/.repo" && -f "$source_dir/build.sh" ]] || die "Invalid OpenHarmony tree: $source_dir"
source_dir=$(cd "$source_dir" && pwd -P)
[[ "$root/" != "$source_dir/"* ]] || die "Port must be outside the source tree"
[[ ! -L "$root/.build" && ! -L "$root/.build/openharmony" ]] || die "Invalid isolation directory"
export PANTHER_MODULES
PANTHER_MODULES=${PANTHER_MODULES:-$root/.build/inputs/modules}
[[ -d "$PANTHER_MODULES" ]] && (cd "$PANTHER_MODULES" && sha256sum --quiet -c "$root/baselines/modules.sha256") || die "Check kernel modules in PANTHER_MODULES"
PANTHER_MODULES=$(realpath "$PANTHER_MODULES")
lib=${LIBTINFO5:-$root/.build/inputs/libtinfo.so.5}
[[ -s "$lib" ]] || die "Set LIBTINFO5 to the x86_64 libtinfo.so.5 file"
export LIBTINFO5
LIBTINFO5=$(realpath "$lib")
cd "$root"
mkdir -p .build
exec 8>.build/prepare.lock
flock -n 8 || die "Another build is running"
tree=.build/openharmony
if [[ ! -e $tree ]]; then
  tmp=$(mktemp -d .build/prepare.XXXXXXXX)
  rsync -a --exclude=/out/ "$source_dir/" "$tmp/"
  printf '%s\n' "$source_dir" > "$tmp/.repo/ohos7-origin"
  mv -T "$tmp" "$tree"
fi
[[ ! -L $tree/.repo && -f $tree/.repo/ohos7-origin && $(cat "$tree/.repo/ohos7-origin") == "$source_dir" ]] ||
  die "Isolated copy belongs to another source. Move .build/openharmony aside first."
echo "Build ID: $id"
exec scripts/build-ohos.sh --source "$tree" --build-id "$id" "${flags[@]}"
