#!/usr/bin/env bash
set -eo pipefail
work=$(cd "$(dirname "$0")" && pwd)
cd "${OHOS_ROOT:-$HOME/github/OHOS-Pixel7-repro/.build/openharmony}"
o=$PWD/out/panther
v=$PWD/vendor/default/binary/artifacts/js_engine_url
src=$PWD/arkcompiler/jsvm
ll=$PWD/third_party/nghttp2/third-party/llhttp
mkdir -p "$work/obj/arkcompiler/jsvm"
cd "$work/obj/arkcompiler/jsvm"
cp "$v/v8/arm64/libv8_shared.so" .
export TARGET_GEN_DIR=$work/gen2 TARGET_CPU=arm64 PREFIX=$v/llvm/bin SYSROOT=$o/obj/third_party/musl DEPENDENCY_TAG=default JSVM_PATH=$src LIB_ROOT_DIR=$o CMAKE_PATH=$o/../../prebuilts/cmake/linux-x86/bin/cmake
for f in "$ll"/src/*.c; do "$PREFIX/clang" --target=aarch64-linux-ohos --sysroot="$SYSROOT" -fPIC -O2 -I"$ll/include" -c "$f"; done
"$PREFIX/llvm-ar" rcs libllhttp.a *.o
z=$o/../../third_party/zlib
mkdir -p zobj
for f in adler32 compress crc32 deflate gzclose gzlib gzread gzwrite infback inffast inflate inftrees trees uncompr zutil; do
 "$PREFIX/clang" --target=aarch64-linux-ohos --sysroot="$SYSROOT" -DHAVE_UNISTD_H -fPIC -O2 -I"$z" -c "$z/$f.c" -o "zobj/$f.o"
done
"$PREFIX/llvm-ar" rcs libz.a zobj/*.o
cd "$o"
export INCLUDE_DIRS="-I$o/obj/third_party/openssl/build_all_generated/include -I$v/v8-include/v8-include -I$ll/include -I$src/src -I$src/interface/kits"
for d in $(grep -hoE -- '-I[^ ]+' $(find obj/foundation/resourceschedule/resource_schedule_service obj/base/hiviewdfx -name ressched_client.ninja -o -name libfaultloggerd.ninja -o -name libhisysevent.ninja -o -name hitrace_meter.ninja) | awk '!a[$0]++' | cut -c3-) ../../third_party/{libuv/include,icu/icu4c/source/common,icu/icu4c/source/i18n,openssl/include,zlib} ../../base/startup/init/interfaces/innerkits/include/param; do
 if [ -d "$d" ]; then INCLUDE_DIRS+=" -I$(realpath "$d")"; fi
done
source "$src/build_jsvm_inter.sh"
do_env 0
export CMAKE_SHARED_LINKER_FLAGS="-L$work/obj/arkcompiler/jsvm"
do_configure
"$CMAKE_PATH" -S "$src" -B "$work/gen2/build" "-DCMAKE_SHARED_LINKER_FLAGS=$CMAKE_SHARED_LINKER_FLAGS"
"$CMAKE_PATH" --build "$work/gen2/build" -j 12
"$PREFIX/llvm-strip" --strip-unneeded -o "$work/libjsvm.so" "$work/gen2/build/libjsvm.so"
cp "$work/obj/arkcompiler/jsvm/libv8_shared.so" "$work"
cd "$work"
sha256sum libjsvm.so libv8_shared.so > SHA256SUMS
