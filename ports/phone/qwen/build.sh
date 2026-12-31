#!/usr/bin/env bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
sdk=${OHOS_SDK:-/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/native}
deps=${1:?OpenHarmony tree}
out=${2:?new output directory}
mkdir "$out"
# __FILE__ in JSON diagnostics embeds the compiler include path.
deps=$(cd "$deps" && pwd -P)
out=$(cd "$out" && pwd -P)
mkdir -p "$out/out/sa30/qwen"
ln -s "$deps" "$out/out/sa30/qwen/deps"
cd "$out"
deps=out/sa30/qwen/deps
panther=$deps/out/panther
cc=("$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot"
    -std=c++17 -Wall -Wextra -Werror -fno-exceptions -DJSON_NOEXCEPTION -O2
    -I"$deps/third_party/json/single_include")
"${cc[@]}" -I"$deps/third_party/openssl/include" -I"$panther/obj/third_party/openssl/build_all_generated/include" \
   -fPIC -c "$src/qwen.cpp" -o "$out/qwen.o"
"${cc[@]}" -static-libstdc++ -shared "-Wl,--version-script=$src/qwen.map" -Wl,-z,defs,-soname,libsa30_qwen.so \
    "$out/qwen.o" "$panther/thirdparty/openssl/libssl_openssl.z.so" "$panther/thirdparty/openssl/libcrypto_openssl.z.so" -o "$out/libsa30_qwen.so"
"$sdk/llvm/bin/llvm-strip" --strip-unneeded "$out/libsa30_qwen.so"
shasum -a256 "$out/libsa30_qwen.so"
