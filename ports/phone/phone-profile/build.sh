#!/usr/bin/env bash
# Rebuild the changed platform objects and assemble the panther video image.
set -euo pipefail
umask 077
: "${OHOS_ROOT:?Specify the pinned OHOS source and product tree}"
: "${BASE:?Specify the verified video-rollup image directory}"
: "${WORK:?Specify a fresh absolute output path}"
[[ "$WORK" = /* && "$BASE" = /* && "$OHOS_ROOT" = /* ]] || exit 2
cd "$(dirname "$0")/../../.."
m=ports/phone/phone-profile
sdk="$OHOS_ROOT/prebuilts/ohos-sdk/linux/26.0.0/native"
mkdir -p "$WORK"
for name in map lib v4 probe; do
    if [[ -e "$WORK/$name" || -L "$WORK/$name" ]]; then
        echo "Refusing to overwrite $WORK/$name" >&2
        exit 1
    fi
done
node "$m/test-bd.mjs"
python3 -B -m unittest discover -s tests -p 'test_phone*.py'
python3 -B -m unittest discover -s tests -p 'test_video*.py'
python3 -B -m unittest discover -s tests -p 'test_fcodec.py'
python3 -B "$m/build-runtime.py" "$WORK/map"
python3 -B "$m/build-musl.py" "$WORK/lib"
mkdir "$WORK/v4"
cp -a "$WORK/map" "$WORK/lib" "$WORK/v4/"
python3 -B tools/video/fcodec_build.py "$OHOS_ROOT" "$WORK/v4/portrait" --sdk "$sdk"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Werror -O2 "$m/probe.c" -o "$WORK/probe" -ldl
# Pin the ext4 superblock and inode write times to the verified release.
E2FSPROGS_FAKE_TIME=1798534418 python3 -B scripts/phone_profile.py "$BASE" "$OHOS_ROOT/out/panther" "$WORK/v4"
(cd "$WORK/v4/images" && sha256sum -c SHA256SUMS)
(cd "$WORK/v4/images" && sha256sum -c - <<'SUMS'
b837c92c51903210406e41051f5b965e82416bbb997d989ff6ef76fe533c20c1  super.img
9563edf4bfb1d7f8ebc024f077f6bb52c9a5f10815dc27f22d2369c6c05eb302  system.img
SUMS
)
