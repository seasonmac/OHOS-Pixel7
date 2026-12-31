#!/bin/bash
# Offline HDI discovery tool. No Android runtime or user data required.
set -euo pipefail
export LC_ALL=C
root=${1:?input directory}
work=${2:?fresh build directory}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
ohos=${FP_OHOS_HEADERS:-out/p1-preset/live/ohos}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
src=$(cd "$(dirname "$0")" && pwd)
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
hdf=$ohos/drivers/hdf_core/interfaces/inner_api
iam=$ohos/out/panther/gen/drivers/interface
(cd "$iam" && shasum -a256 -c <<'HASH'
2158ae6779ae85cad40a606d1cb5bf6a9c76c576590694ea62129bd2234a6777  pin_auth/v3_0/pin_auth_interface_proxy.h
fba5fd2a4e63588e678774a7a20fca52a0c2df709d519c4e4675d5044fc449d8  user_auth/v4_0/user_auth_interface_proxy.h
HASH
)
test "$(shasum -a256 "$gen/v2_0/fingerprint_auth_interface_proxy.h" |cut -d' ' -f1)" = a7c1092dcf22647f0f19de96b9655e4a4a8f5a4ad6d14a63b5e1a95056978a8a
mkdir "$work"
mkdir "$work/link"
libs=()
for manifest in system iam; do
    while read -r hash path; do
        file=$work/link/${path##*/}
        "$debugfs" -R "dump $path $file" "$img"
        test "$(shasum -a256 "$file" |cut -d' ' -f1)" = "$hash"
        libs+=("$file")
    done <"$src/$manifest.sha256"
done
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c++17 \
    -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti -nostdlib++ \
    -isystem "$gen" -isystem "$(dirname "$gen")" -isystem "$iam" -isystem "$iam/pin_auth" -isystem "$iam/user_auth" \
    -isystem "$hdf/hdi" -isystem "$hdf/osal/uhdf" -isystem "$ohos/drivers/hdf_core/adapter/uhdf2/ipc/include" \
    -isystem "$hdf/core" -isystem "$hdf/utils" -isystem "$ohos/commonlibrary/c_utils/base/include" \
    -isystem "$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include" \
    -isystem "$ohos/third_party/bounds_checking_function/include" \
    "$src/iam.cpp" "${libs[@]}" \
    -Wl,-z,defs,-z,now,-z,relro,-rpath,/system/lib64/chipset-sdk-sp:/system/lib64/platformsdk -o "$work/fp-iam"
shasum -a256 "$work/fp-iam"
