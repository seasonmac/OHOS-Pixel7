#!/usr/bin/env bash
# Do not modify system packages, existing checkouts or global Git configuration.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$root"
[[ ! -L .build ]] || exit 2
mkdir -p .build/{inputs,download}
exec 6>.build/fetch.lock
flock -n 6 || exit 1
tmp=$(mktemp -d .build/download/fetch.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
if [[ ! -s ${LIBTINFO5:-.build/inputs/libtinfo.so.5} ]]; then
  url=https://archive.ubuntu.com/ubuntu/pool/universe/n/ncurses/libtinfo5_6.3-2ubuntu0.4_amd64.deb
  curl -fLSs --retry 3 "$url" -o "$tmp/host.deb"
  echo "ced0914b02b9ea9b1a221c1d273eb454dbb2630a9a2976043044a99be5495a28  $tmp/host.deb" | sha256sum -c -
  dpkg-deb -x "$tmp/host.deb" "$tmp/host"
  cp "$tmp/host/lib/x86_64-linux-gnu/libtinfo.so.5.9" .build/inputs/libtinfo.so.5
fi
[[ ${1:-} != --host-only ]] || exit 0
python3 scripts/fetch-taihe.py
dest=.build/pantah-stock
if [[ ! -e $dest ]]; then
  mkdir "$tmp/kernel"
  (
    cd "$tmp/kernel"
    repo init --standalone-manifest -u "file://$root/baselines/pantah-kernel.xml" \
      --depth=10 -g all --repo-url=https://github.com/GerritCodeReview/git-repo
    repo sync -c -j4 --fail-fast
  )
  mv -T "$tmp/kernel" "$dest"
fi
[[ ! -L $dest && -x $dest/build_pantah.sh ]] || {
  echo "Invalid pantah checkout: $dest" >&2; exit 1; }
(cd "$dest" && .repo/repo/repo manifest -r -o -) | sed 's/[[:blank:]]*$//' > "$tmp/manifest.xml"
cmp "$tmp/manifest.xml" baselines/pantah-kernel.xml
