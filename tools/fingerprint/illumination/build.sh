#!/bin/bash
set -euo pipefail
export LC_ALL=C
root=${1:?CP3A input directory}
work=${2:?new build directory}
src=$(cd "$(dirname "$0")" && pwd)
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
test "$(shasum -a256 "$gen/v2_0/fingerprint_auth_types.h" |cut -d' ' -f1)" = 2e6351f58b26ab8a053a35d86440efec747137dbfa74ded52e1f96b126b524ad
mkdir "$work"
python3 - "$root" > "$work/cp3a_geometry.h" <<'PY'
from pathlib import Path
import sys
from tools.fingerprint.static_config import static_config
from tools.fingerprint.storage_stage import verify
files = verify(Path(sys.argv[1]))
assert b'vendor.primarydisplay.lhbm.frames_to_reach_peak_brightness=2' in files['private/build.prop'].splitlines()
assert b'persist.vendor.udfps.lhbm_controlled_in_hal_supported=true' in files['private/build.prop'].splitlines()
for name, value in zip(('X', 'Y', 'RADIUS'), static_config(files['private/libgf_hal.so'], 7)):
    print('#define CP3A_'+name, value)
PY
cc=("$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17
    -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti -I"$gen" -I"$work")
"${cc[@]}" -nostdlib++ -Wl,-z,defs,-z,now,-z,relro "$src/preflight.cpp" -o "$work/fp-preflight"
"${cc[@]}" -c "$src/controller.cpp" -o "$work/controller.o"
"$sdk/llvm/bin/llvm-ar" rcs "$work/libpanther_lhbm.a" "$work/controller.o"
shasum -a256 "$work/fp-preflight" "$work/libpanther_lhbm.a"
