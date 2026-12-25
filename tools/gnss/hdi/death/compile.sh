#!/bin/bash
# Compile the staged copy, optionally linking a private test library.
set -euo pipefail
src=${1:?staged hdi_service directory}
obj=${2:?output object}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ohos=${GNSS_OHOS_HEADERS:-out/p1-preset/live/ohos}
inputs=(-c "$src/gnss_interface_impl.cpp")
if [[ ${3:-} == --link ]]; then
    shift 3
    inputs=("$src/gnss_interface_impl.cpp" "$src/location_vendor_interface.cpp" "$src/string_utils.cpp"
        -Wl,--strip-debug
        -shared -nostdlib++ -fsigned-char -fno-common -fno-strict-aliasing -mbranch-protection=pac-ret
        -flto=thin -fsanitize=cfi -fsanitize-cfi-cross-dso -fvisibility=default
        -Wl,-z,defs,-soname,libgnss_interface_service_2.0.z.so "$@")
fi
gen=$ohos/out/panther/gen/drivers/interface
hdf=$ohos/drivers/hdf_core/interfaces/inner_api
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
    -include "$(dirname "$0")/system_abi.h" \
    -O2 -Wall -Wextra -Werror -Wno-unused-parameter -fno-exceptions -fno-rtti -fPIC \
    -isystem "$gen" -isystem "$gen/location/gnss" \
    -isystem "$ohos/base/hiviewdfx/hilog/interfaces/native/innerkits/include" \
    -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" -isystem "$hdf/core" -isystem "$hdf/utils" \
    -isystem "$ohos/drivers/hdf_core/adapter/uhdf2/ipc/include" \
    -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" \
    "${inputs[@]}" -o "$obj"
