#!/bin/bash
set -euo pipefail
export LC_ALL=C
src=$(cd "$(dirname "$0")" && pwd)
ref=${1:?OHOS camera header tree}
out=${2:?output directory}
log=${3:-out/trio2/jan29.log}
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
enum_only=${HWL_ENUM_ONLY:-0}
[[ $enum_only == 0 || $enum_only == 1 ]]
if [[ $enum_only == 1 && ${HWL_PREVIEW:-0} != 0 ]]; then
    echo "HWL_ENUM_ONLY cannot enable preview" >&2
    exit 2
fi
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/*; rmdir "$tmp"' EXIT
python3 -B "$src/manifest.py" "$log" > "$tmp/report.h"
ninja="$ref/out/panther/obj/drivers/peripheral/camera/hdi_service/v1_0/camera_host_service_1.0.ninja"
flags=()
if [[ ${HWL_KIT_STREAM:-0} == 1 ]]; then
    [[ ${HWL_KIT_DISPLAY:-0} == 0 && ( ${HWL_KIT_CP2A:-0} == 1 || ${HWL_KIT_SYNTH:-0} == 1 ) ]]
    flags+=(-DHWL_KIT_STREAM)
fi
if [[ ${HWL_KIT_CP2A:-0} == 1 ]]; then
    [[ ${HWL_ENUM_ONLY:-0} == 0 && ${HWL_PREVIEW:-0} == 1 && ${HWL_DRIVER_BINDER:-0} == 0 && ${HWL_KIT_SYNTH:-0} == 0 ]]
    flags+=(-DHWL_KIT_CP2A)
fi
if [[ ${HWL_KIT_SYNTH:-0} == 1 ]]; then
    [[ $enum_only == 0 && ${HWL_PREVIEW:-0} == 1 ]]
    flags+=(-DHWL_KIT_SYNTH)
fi
if [[ $enum_only == 1 ]]; then flags+=(-DHWL_ENUM_ONLY); fi
while read -r flag; do
    dir="$ref/out/panther/${flag#-I}"
    if [[ -d $dir ]]; then flags+=(-isystem "$dir"); fi
done < <(sed -n 's/^include_dirs = //p' "$ninja" | tr ' ' '\n')
libs=()
preview_libs=()
if [[ ${HWL_PREVIEW:-0} == 1 ]]; then
    flags+=(-DHWL_PREVIEW)
    preview_libs+=(chipset-sdk-sp/libsurface.z.so chipset-sdk/libbuffer_producer_sequenceable_1.0.z.so)
fi
for lib in ${preview_libs[@]+"${preview_libs[@]}"} chipset-sdk/libmetadata.z.so chipset-sdk-sp/libc++.so chipset-sdk-sp/libutils.z.so; do
    path="$tmp/${lib##*/}"
    "$debugfs" -R "dump /system/lib64/$lib $path" "$img"
    libs+=("$path")
done
(cd "$tmp" && shasum -a256 -c <<'SUM'
5e0108d4ed5e36c75087a46ccb7088487b88cb1e7ab235c1d6b51e77a61f0dfb  libmetadata.z.so
f839c97d9d2e0d121e293009e7c50857c6eb7583c5422d7a1929268c16cb5afd  libc++.so
e453e067a540ee2e5d658b5f478c97dd13b16459e2a37dfdff42cb5c5dab304c  libutils.z.so
SUM
)
name=libpanther_camera_vdi.z.so
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -nostdlib++ \
    -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__ -DHITRACE_LOG_ENABLED \
    -shared -fPIC -I"$tmp" "${flags[@]}" "$src/host.cpp" "${libs[@]}" \
    -Wl,-z,defs,-soname,"$name",-rpath,/system/lib64/chipset-sdk:/system/lib64/chipset-sdk-sp \
    -o "$tmp/$name"
"$sdk/llvm/bin/llvm-readelf" --dyn-syms "$tmp/$name" | grep 'GLOBAL .* hdfVdiDesc$'
if [[ $enum_only == 1 ]]; then
    python3 -B "$src/check_enum.py" "$sdk/llvm/bin/llvm-readelf" "$tmp/$name"
fi
mv "$tmp/$name" "$out/$name"
shasum -a256 "$log" "$out/$name"
