#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$root/build.sh" "$tmp/"
mkdir "$tmp/baselines"
cp "$root/baselines/modules.sha256" "$tmp/baselines/"
root=$tmp
cd "$tmp"
"$root/build.sh" --help | grep -F openharmony-7.0
if "$root/build.sh" --source "$tmp/missing" >log 2>&1; then exit 1; fi
grep -F 'Invalid OpenHarmony' log
if "$root/build.sh" --build-id ../outside >log 2>&1; then exit 1; fi
grep -F 'Invalid build ID' log
mkdir -p src/.repo
touch src/build.sh
if PANTHER_MODULES="$tmp" "$root/build.sh" --source "$tmp/src" >log 2>&1; then exit 1; fi
grep -F 'modules' log
test ! -e src/.repo/ohos7-overlay.json
