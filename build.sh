#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd -P)"
source_dir="$root/../openharmony-7.0"
id="panther-$(date -u +%Y%m%d-%H%M%S)-$$"
flags=()
all=0
if (( $# == 0 )); then all=1; fi
phone_args=()
source_set=0
kid=
export PATH="$HOME/bin:$PATH"
die() { echo "$*" >&2; exit 2; }
while (($#)); do
  case "$1" in
    --sync-developer-mode) phone_args+=("$1"); shift ;;
    --p0-files) phone_args+=("$1" "${2:?}" "${3:?}" "${4:?}"); shift 4 ;;
    --inputs|--kernel-artifacts|--p0-reference|--p0-comparison|--dev-rs-sha256) phone_args+=("$1" "${2:?}"); shift 2 ;;
    --source) source_set=1; source_dir=${2:?}; shift 2 ;;
    --build-id) id=${2:?}; shift 2 ;;
    --all) all=1; shift ;;
    --kernel-id) kid=${2:?}; shift 2 ;;
    --gn-only) flags+=(--gn-only); shift ;;
    -h|--help)
      echo "Usage: ./build.sh [--source ../openharmony-7.0] [--build-id ID] [--gn-only | --all [--sync-developer-mode] [--inputs DIR] [--kernel-artifacts DIR] [--p0-reference DIR | --p0-files PACKAGES COMPONENTS PINNED [--p0-comparison DIR] [--dev-rs-sha256 SHA256]]]"
      echo "No arguments: --all. Use pinned phone162 inputs. See README.md."
      exit 0 ;;
    *) die "Unknown option: $1" ;;
  esac
done
[[ $id =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]] || die "Invalid build ID: $id"
if (( all )); then
  [[ -z ${flags[*]-} && $source_set == 0 ]] || die "Use --source and --gn-only only for standalone OHOS builds"
  [[ -z $kid ]] || die "Stock kernel IDs are incompatible. Use --kernel-artifacts for 6.1.162"
  export LC_ALL=C
  export PATH="$PATH:/usr/sbin:/usr/local/opt/e2fsprogs/sbin:/opt/homebrew/opt/e2fsprogs/sbin"
  exec python3 "$root/scripts/phone162.py" --build-id "$id" ${phone_args[@]+"${phone_args[@]}"}
fi
[[ -z $kid && -z ${phone_args[*]-} ]] || die "Phone inputs require --all"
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
