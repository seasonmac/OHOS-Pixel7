#!/bin/bash
# Build the private service, the client of the real driver, and the bootstrap.
set -euo pipefail
export LC_ALL=C
root=${1:?CP3A root}
work=${2:?new output directory}
src=$(cd "$(dirname "$0")" && pwd)
ref=${FP_DRIVER_HEADERS:-"$root/driver-ref"}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
gen=${FP_HDI_GEN:-"$root/reference/out/panther/gen/drivers/interface/fingerprint_auth"}
test "$(shasum -a256 "$gen/v2_0/all_in_one_executor_proxy.h" |cut -d' ' -f1)" = f145110f72691df676a867af049a2cbd555636d221ac8ef76ddf99544e0ebfb2
test "$(shasum -a256 "$ref/drivers/hdf_core/interfaces/inner_api/host/shared/hdf_device_desc.h" |cut -d' ' -f1)" = dc55b835ac676138e1616cd3d0efecd54ac3d0d6d39944519111c7d918d65bdd
bash "$src/build.sh" "$root" "$work"
libs=()
while read -r hash path; do
    file=$work/link/${path##*/}
    "$debugfs" -R "dump $path $file" "$img"
    test "$(shasum -a256 "$file" |cut -d' ' -f1)" = "$hash"
    libs+=("$file")
done <"$src/bind.sha256"
ninja="$ref/out/panther/obj/drivers/peripheral/camera/hdi_service/v1_0/camera_host_service_1.0.ninja"
flags=(-I"$src/.." -I"$work" -isystem "$gen" -isystem "$(dirname "$gen")")
while read -r flag; do
    dir="$ref/out/panther/${flag#-I}"
    if [[ -d $dir ]]; then flags+=(-isystem "$dir"); fi
done < <(sed -n 's/^include_dirs = //p' "$ninja" | tr ' ' '\n')
common=(--target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2
    -Wl,-z,now,-z,defs,-z,relro,-rpath,/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk:/vendor/lib64)
cxx=("$sdk/llvm/bin/clang++" "${common[@]}" "${flags[@]}" -std=c++17 -fno-exceptions -fno-rtti -nostdlib++
    -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__ -DHITRACE_LOG_ENABLED
    -shared -fPIC -fvisibility=hidden)
base=("$work/link/libutils.z.so" "$work/link/libc++.so")
"${cxx[@]}" "$src/private_service.cpp" "$work/libpanther_sensor_info.a" "${base[@]}" \
    -Wl,-soname,libfingerprint_auth_interface_service_2.0.z.so -o "$work/panther-service.so"
"${cxx[@]}" "$src/private_dispatch.cpp" "${libs[@]}" "${base[@]}" -ldl -o "$work/panther-dispatch.so"
"$sdk/llvm/bin/clang" "${common[@]}" "$src/private_bind.c" -ldl -o "$work/fp-bind"
shasum -a256 "$work/fp-bind" "$work/panther-service.so" "$work/panther-dispatch.so"
# UID 1115 variant: no query library and no fork in the service host.
"${cxx[@]}" -DPANTHER_UID_HOST "$src/private_service.cpp" "${base[@]}" \
    -Wl,-soname,libfingerprint_auth_interface_service_2.0.z.so -o "$work/panther-host.so"
"$sdk/llvm/bin/clang" "${common[@]}" -DPANTHER_UID_HOST "$src/private_bind.c" \
    "$work/libpanther_sensor_info.a" -ldl -o "$work/fp-host"
shasum -a256 "$work/fp-host" "$work/panther-host.so"
