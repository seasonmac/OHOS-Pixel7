#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
case_root="$(mktemp -d)"
trap 'rm -rf "$case_root"' EXIT
source_tree="$case_root/.build/openharmony"
config=vendor/google/panther/config.json
mkdir -p "$case_root/scripts" "$case_root/overlay/$(dirname "$config")" "$source_tree/.repo"
cp "$root/scripts/stage-ohos.sh" "$case_root/scripts/"
touch "$source_tree/build.sh"
printf 'v1\n' > "$case_root/overlay/$config"

stage() { bash "$case_root/scripts/stage-ohos.sh" --source "$source_tree"; }
stage
stage
grep -Fx v1 "$source_tree/$config"
printf 'v2\n' > "$case_root/overlay/$config"
stage
grep -Fx v2 "$source_tree/$config"
printf 'external edit\n' > "$source_tree/$config"
if stage; then
  printf 'conflicting edit was overwritten\n' >&2
  exit 1
fi
grep -Fx 'external edit' "$source_tree/$config"
mv "$source_tree/.repo" "$case_root/external"
ln -s "$case_root/external" "$source_tree/.repo"
if stage > "$case_root/log" 2>&1; then exit 1; fi
grep -F 'Use an isolated' "$case_root/log"
