#!/usr/bin/env bash
# Exercise the sibling layout without a full repo checkout or device.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
mkdir -p port/{scripts,patches,baselines,device/board,overlay/vendor} openharmony-7.0/{.repo/repo,project} modules
cp "$root/build.sh" port/
cp "$root/scripts/"{build-ohos,stage-ohos}.sh port/scripts/
echo manifest > port/baselines/openharmony.xml
echo board > port/device/board/test
echo product > port/overlay/vendor/test
echo test > modules/test.ko
(cd modules && sha256sum test.ko) > port/baselines/modules.sha256
echo lib > libtinfo.so.5
export PANTHER_MODULES="$tmp/modules" LIBTINFO5="$tmp/libtinfo.so.5"
echo 'project test.patch' > port/patches/series
echo original > openharmony-7.0/project/file
cat > port/patches/test.patch <<'PATCH'
--- a/file
+++ b/file
@@ -1 +1 @@
-original
+patched
PATCH
cat > openharmony-7.0/.repo/repo/repo <<'SH'
#!/bin/bash
echo manifest > "$4"
SH
cat > openharmony-7.0/build.sh <<'SH'
#!/bin/bash
set -e
grep -Fx patched project/file
test -s device/board/test
test -s vendor/test
test -s device/board/google/panther/modules/test.ko
[[ "$*" == "--product-name panther --build-target images --build-only-gn" ]]
SH
chmod +x openharmony-7.0/{build.sh,.repo/repo/repo}
port/build.sh --gn-only --build-id first
port/build.sh --gn-only --build-id second
grep -Fx original openharmony-7.0/project/file
test ! -e openharmony-7.0/device
echo extra >> port/patches/test.patch
if port/build.sh --gn-only --build-id changed >log 2>&1; then exit 1; fi
grep -F 'Patch series changed' log
sed -i '$d' port/patches/test.patch
echo original > port/.build/openharmony/project/file
if port/build.sh --gn-only --build-id restored >log 2>&1; then exit 1; fi
grep -F 'Patched sources changed' log
mv openharmony-7.0/.repo metadata
ln -s "$tmp/metadata" openharmony-7.0/.repo
if port/build.sh --gn-only --build-id linked >log 2>&1; then exit 1; fi
grep -F 'Invalid OpenHarmony' log
test ! -e metadata/ohos7-origin
