#!/bin/bash
# No linker, device, account access or runtime service calls.
set -euo pipefail
export LC_ALL=C
root=${1:?CP3A input root}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ohos=${FP_OHOS_HEADERS:-out/p1-preset/live/ohos}
src=$(cd "$(dirname "$0")" && pwd)
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
hdf=$ohos/drivers/hdf_core/interfaces/inner_api
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
    -Wall -Wextra -Werror -fsyntax-only -fno-exceptions -fno-rtti \
    -isystem "$(dirname "$gen")" -isystem "$ohos/out/panther/gen/drivers/interface" \
    -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" -isystem "$hdf/core" -isystem "$hdf/utils" \
    -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" "$src/useriam.cpp"
echo 'UserAuth 4.1 / FingerprintAuth 2.0 declarations checked'
python3 -B -m tools.fingerprint.contract.stock "$root" "$sdk/llvm/bin/llvm-nm"
