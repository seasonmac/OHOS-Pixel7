#!/usr/bin/env bash
# Keep the experimental sources intact and reproduce the on-device EGL variant.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d "$PWD/phone24.XXXXXXXX")
cp -R "$src/." "$work/"
patch -s -d "$work" -p1 -F0 < "$src/phone24.patch"
dir=$(bash "$work/package_local.sh" | tee "$work/package.log" | tail -n1)
(cd "$dir/rootfs" && sed 's|  /|  |' "$src/tested.sha256" | shasum -a256 -c -) || { [[ ${1:-} == --audit-files ]] || exit 1; }
echo "$dir/rootfs"
