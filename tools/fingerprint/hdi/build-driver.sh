#!/bin/bash
# Build an isolated loader. Only the system's runtime libraries may be loaded.
set -euo pipefail
export LC_ALL=C
out=${1:?new work directory}
ref=${FP_DRIVER_HEADERS:-out/trio2/driver-ref}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
hdf=$ref/drivers/hdf_core/interfaces/inner_api
src=$(cd "$(dirname "$0")" && pwd)
mkdir "$out"
test "$(shasum -a256 "$hdf/host/shared/hdf_device_desc.h" |cut -d' ' -f1)" = dc55b835ac676138e1616cd3d0efecd54ac3d0d6d39944519111c7d918d65bdd
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -Wall -Wextra -Werror -O2 -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__ \
    -isystem "$hdf/host/shared" -isystem "$hdf/host/uhdf" -isystem "$hdf/core" \
    -isystem "$hdf/utils" -isystem "$hdf/osal/uhdf" -isystem "$ref/third_party/bounds_checking_function/include" \
    "$src/driver.c" -Wl,-z,now,-z,defs,-z,relro,-rpath,/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk:/vendor/lib64 \
    -ldl -o "$out/fp-driver"
"$sdk/llvm/bin/llvm-readelf" -d "$out/fp-driver" |grep NEEDED
shasum -a256 "$out/fp-driver"
