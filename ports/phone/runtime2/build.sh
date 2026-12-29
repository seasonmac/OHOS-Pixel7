#!/usr/bin/env bash
set -euo pipefail
: "${OHOS_ROOT:?Set OHOS_ROOT to the panther source tree}"
out=${1:?Supply an unused absolute output directory}
[[ $out = /* ]] || exit 2
cd "$(dirname "$0")"
compiler="$OHOS_ROOT/out/panther/clang_x64/arkcompiler/ets_frontend/es2abc"
node test.mjs
node test-tabs.mjs
mkdir "$out"
mkdir "$out/core" "$out/hds"
for file in core/authentication hds/hdsmaterial hds/hdsbasecomponent; do
    "$compiler" --module --extension js --target-api-version 23 --output "$out/$file.abc" "${file#*/}.js"
done
cc -Wall -Wextra -Werror ../player-start/test_launch.c -o "$out/test_launch"
(cd "$out"; ./test_launch)
python3 -B ../player-start/build.py "$OHOS_ROOT/out/panther" "$out/spawn"
(cd "$out"; sha256sum core/authentication.abc hds/hdsmaterial.abc hds/hdsbasecomponent.abc spawn/candidate/libappspawn_common.z.so > SHA256SUMS; sha256sum -c SHA256SUMS)
