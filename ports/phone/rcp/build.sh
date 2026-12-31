#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
root=${OHOS_ROOT:-$HOME/github/OHOS-Pixel7-repro/.build/openharmony}
out=${RCP_OUT:-$HOME/github/pixel7-ohos-port/ohos7/out/rcp01}
mkdir -p "$out"
"$root/out/panther/clang_x64/arkcompiler/ets_frontend/es2abc" --module --extension js --target-api-version 23 --output "$out/rcp.abc" rcp.js
sha256sum rcp.js
cd "$out"
sha256sum rcp.abc | tee SHA256SUMS
python3 "$OLDPWD/caps.py"
sha256sum rcp.abc pcid.sc syscap.json > SHA256SUMS
