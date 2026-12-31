#!/usr/bin/env bash
set -euo pipefail

port_root="$(cd "$(dirname "$0")/.." && pwd -P)"
source_dir=
build_id=
gn_flags=()
while (( $# > 0 )); do
  case "$1" in
    --gn-only) gn_flags+=(--build-only-gn); shift ;;
    --source|--build-id)
      if (( $# < 2 )); then
        printf 'Missing value for %s\n' "$1" >&2
        exit 2
      fi
      if [[ "$1" == --source ]]; then source_dir="$2"; else build_id="$2"; fi
      shift 2
      ;;
    *) printf 'Unknown argument: %s\n' "$1" >&2; exit 2 ;;
  esac
done
if [[ ! "$build_id" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ ]]; then
  printf 'Invalid build ID: %s\n' "$build_id" >&2
  exit 2
fi
if [[ ! -d "$source_dir" ]]; then
  printf 'OpenHarmony source directory does not exist: %s\n' "$source_dir" >&2
  exit 2
fi
source_dir="$(cd "$source_dir" && pwd -P)"
if [[ "$source_dir" != "$port_root/.build/"* || -L "$source_dir/.repo" || ! -d "$source_dir/.repo" ]]; then
  printf 'Use an isolated OpenHarmony source tree under %s/.build\n' "$port_root" >&2
  exit 2
fi

exec 9> "$source_dir/.repo/ohos7-build.lock"
flock -n 9 || { printf 'An OHOS build already owns %s\n' "$source_dir" >&2; exit 1; }
output="$port_root/out/$build_id/openharmony"
mkdir -p "$(dirname "$output")"
mkdir "$output"

cd "$source_dir"
.repo/repo/repo manifest -r -o "$output/manifest.xml"
sed -i 's/[[:blank:]]*$//' "$output/manifest.xml"
if ! cmp -s "$output/manifest.xml" "$port_root/baselines/openharmony.xml"; then
  printf 'OpenHarmony manifest differs from the locked baseline.\n' >&2
  exit 1
fi

patch_root="$port_root/patches"
stamp="$source_dir/.repo/ohos7-patches.sha256"
series_hash=$(cd "$patch_root" && sha256sum series *.patch | sha256sum)
patched_files="$source_dir/.repo/ohos7-patched-files.sha256"
if [[ -e "$stamp" ]]; then
  [[ $(cat "$stamp") == "$series_hash" ]] || {
    echo 'Patch series changed. Use a fresh isolated copy.' >&2
    exit 1
  }
  sha256sum --quiet -c "$patched_files" || {
    echo 'Patched sources changed. Use a fresh isolated copy.' >&2
    exit 1
  }
else
  while read -r project filename; do
    [[ $(realpath "$project") == "$source_dir/$project" ]] || {
      echo "Project path escapes isolated tree: $project" >&2
      exit 1
    }
    patch="$patch_root/$filename"
    if git -C "$project" apply --reverse --check "$patch" 2>/dev/null; then
      continue
    fi
    git -C "$project" apply --check "$patch"
    git -C "$project" apply "$patch"
  done < "$patch_root/series"
  # Several patches touch init_firststage.c. Verify the final combined result.
  while read -r project filename; do
    awk -v prefix="$project/" '$1 == "+++" && $2 ~ /^b\// {
      sub(/\r$/, "", $2)
      print prefix substr($2, 3)
    }' "$patch_root/$filename"
  done < "$patch_root/series" | sort -u | while IFS= read -r path; do
    sha256sum -- "$path"
  done > "$patched_files"
  test -s "$patched_files"
  printf '%s\n' "$series_hash" > "$stamp"
fi

"$port_root/scripts/stage-ohos.sh" --source "$source_dir"
export PATH="$HOME/bin:$PWD/prebuilts/build-tools/common/nodejs/current/bin:$PATH"
./build.sh --product-name panther --build-target images "${gn_flags[@]}" \
  2>&1 | tee "$output/build.log"

if (( ${#gn_flags[@]} == 0 )); then
  find out/panther -type f -path '*/images/*' -name '*.img' -print \
    | sort > "$output/images.txt"
  test -s "$output/images.txt"
  (cd out/panther/packages/phone/images && sha256sum system.img vendor.img userdata.img \
      ramdisk.img updater.img eng_system.img > "$output/images.sha256")
fi
