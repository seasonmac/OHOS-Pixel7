#!/bin/bash
set -eu
cd "$(dirname "$0")"
sdk=${SDK:-$HOME/Library/OpenHarmony/Sdk/23/native}
mkdir -p ../../out/wifi
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
  -Wall -Wextra -Werror resolve.c -o ../../out/wifi/resolve
"$sdk/llvm/bin/llvm-readelf" -h ../../out/wifi/resolve | grep -E 'Machine:.*AArch64'
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
  -Wall -Wextra -Werror connect.c -o ../../out/wifi/connect
if [[ -n ${WIFI_SDK_DIR:-} ]]; then
  "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
    -Wall -Wextra -Werror station.c -L"$WIFI_SDK_DIR" -lwifi_sdk.z -o ../../out/wifi/station
fi
