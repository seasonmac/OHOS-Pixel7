#!/bin/bash
# Offline only. No HDC, server access or live execution.
set -euo pipefail
root=${1:?CP3A work root}
work=${2:?new directory}
mode=${3:-display}
[[ $mode == panel || $mode == display ]]
umask 077
mkdir "$work"
tools=tools/fingerprint
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
bin=$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin
lib="$root/cp3a-fp/private/libgf_hal.so"
python3 - "$lib" >"$work/cp3a_geometry.h" <<'PY'
import json
import sys
from pathlib import Path
from tools.fingerprint.static_config import static_config
# Only the Panther branch is allowed. The observed runtime value must match.
selector = 7
x, y, radius = static_config(Path(sys.argv[1]).read_bytes(), selector)
for name, value in zip(('PANTHER_SELECTOR', 'X', 'Y', 'RADIUS'), (selector, x, y, radius)):
    print(f'#define CP3A_{name} {value}')
# The auth_widget FingerPosition uses fractional thousandths and a pixel
# radius in native portrait orientation. Preserve the fractional Y value.
info = dict(sensorType='UNDER_SCREEN_SENSOR', udSensorCenterXInThousandth=x * 1000 / 1080,
            udSensorCenterYInThousandth=y * 1000 / 2400, udSensorRadiusInPx=radius)
print('#define CP3A_WIDGET_INFO', json.dumps(json.dumps(info, separators=(',', ':'))))
PY
flags=(-Wall -Wextra -Werror -O2 -Wl,-z,now,-z,relro,-z,defs)
if [[ $mode == panel ]]; then flags+=(-DPANTHER_PANEL); fi
"$bin/aarch64-linux-android35-clang++" "${flags[@]}" -std=c++17 -fno-exceptions -fno-rtti -nostdlib++ \
    "$tools/goodix_display.cpp" "$lib" -o "$work/goodix-display"
imports=$("$bin/llvm-nm" -D --undefined-only "$work/goodix-display" |awk '$NF ~ /^_ZN6goodix/ {print $NF}')
expected=_ZN6goodix14getDisplayTypeEv
if [[ $mode == panel ]]; then
    expected+='
_ZN6goodix8HalUtils16getDisplayOpRateEv
_ZN6goodix8HalUtils17getDisplayHbmModeEv
_ZN6goodix8HalUtils21getDisplayRefreshRateEv'
fi
test "$imports" = "$expected"
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
test "$(LC_ALL=C shasum -a256 "$gen/v2_0/fingerprint_auth_types.h" |cut -d' ' -f1)" = 2e6351f58b26ab8a053a35d86440efec747137dbfa74ded52e1f96b126b524ad
target=(--target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -I"$work" -I"$gen")
if [[ $mode == panel ]]; then target+=(-DPANTHER_PANEL); fi
"$sdk/llvm/bin/clang" "${target[@]}" -Wall -Wextra -Werror -O2 -c "$tools/fp_display.c" -o "$work/query.o"
"$sdk/llvm/bin/llvm-ar" rcs "$work/libpanther_sensor_info.a" "$work/query.o"
"$sdk/llvm/bin/clang++" "${target[@]}" "${flags[@]}" -std=c++17 -static-libstdc++ \
    "$tools/display_property.cpp" "$work/libpanther_sensor_info.a" -o "$work/fp-display"
python3 "$tools/storage_stage.py" "$root" "$work" display
LC_ALL=C shasum -a256 "$work/storage.tar"
