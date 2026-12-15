#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/port"/{baselines,scripts} "$tmp/openharmony-7.0/.repo"
cp "$root/build.sh" "$tmp/port/"
cd "$tmp/port"
touch ../openharmony-7.0/build.sh
echo data | sha256sum | sed 's/  -$/  test.ko/' >baselines/modules.sha256
cat >scripts/mock <<'SH'
#!/bin/bash
set -eu
name=$(basename "$0")
echo "$name $*" >> trace
case "$name" in
 fetch-deps.sh) mkdir -p .build/inputs; echo lib > .build/inputs/libtinfo.so.5 ;;
 import-modules.py) mkdir -p "$2"; echo data > "$2/test.ko" ;;
 build-ohos.sh) exit "${BUILD_RC:-0}" ;;
esac
SH
chmod +x scripts/mock
for n in fetch-deps.sh import-modules.py build-kernel.sh build-ohos.sh package-panther.sh; do
  ln -s mock "scripts/$n"
done
if ./build.sh --build-id test --all >log 2>&1; then exit 1; fi
grep -F 'PANTHER_BOOT_INPUT' log
test ! -e trace
echo input > "$tmp/firmware.img"
export PANTHER_BOOT_INPUT="$tmp/firmware.img"
./build.sh --all --build-id test
test "$(cut -d' ' -f1 trace|paste -sd,)" = fetch-deps.sh,build-kernel.sh,import-modules.py,build-ohos.sh,package-panther.sh
grep -Fx 'package-panther.sh test test' trace
: >trace
if BUILD_RC=1 ./build.sh --all --kernel-id old --build-id second; then exit 1; fi
! grep -E '^package-panther|^build-kernel' trace
