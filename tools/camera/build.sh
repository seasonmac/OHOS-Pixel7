#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-camera
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
    -Wall -Wextra -Werror tools/camera/list.cpp -lohcamera -o out/p1-camera/list
if [[ -n ${LWIS_INCLUDE:-} ]]; then
    LC_ALL=C shasum -a 256 "$LWIS_INCLUDE/lwis_commands.h" |grep -q '^bea220cdbfbf5aa62220b35378ef0c2b5f1ce34ad06334f100e7bdd255aa6fe3 '
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
        -Wall -Wextra -Werror -I"$LWIS_INCLUDE" tools/camera/dma.c -lnative_buffer -lnative_window -o out/p1-camera/dma
    for tool in info identity; do
        "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
            -Wall -Wextra -Werror -I"$LWIS_INCLUDE" "tools/camera/$tool.c" -o "out/p1-camera/$tool"
    done
fi
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
    -Wall -Wextra -Werror tools/camera/fence.cpp -Wl,--no-as-needed -lohcamera -ldl -o out/p1-camera/fence-probe
# Force the opposite dependency order relative to the regular Camera NDK app.
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 \
    -Wall -Wextra -Werror tools/camera/fence.cpp -Wl,--no-as-needed -lnative_fence -lohcamera -ldl \
    -o out/p1-camera/fence-first
