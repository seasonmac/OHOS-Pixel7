#!/bin/bash
# Run from repository root. No changes to linker configuration or system libraries.
set -euo pipefail
serial=${1:?panther serial}
q=${2:?new output directory}
rs=${3:?hdr01 product header tree}
base=${4:?product libc++ and libutils tree}
out=${5:?Skia header tree with diag162.ahotwpad}
candidate=${6:?libpanther_vk.so candidate}
s=tools/graphics/present
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir "$q"
cp "$candidate" "$q/libpanther_vk.so"
hdc -t "$serial" file recv /system/lib64/chipset-sdk-sp/libsurface.z.so "$q/surface.so"
python3 - "$q" "$rs" "$sdk" "$base" <<'PY'
from pathlib import Path
import subprocess as sp, shlex, sys
d, tree, sdk, base = [Path(x).resolve() for x in sys.argv[1:]]
product = tree/'out/panther'
src = product/'rsOwner.Hdm4lPrl/rs'
headers = base/'prebuilts/clang/ohos/linux-x86_64/llvm/include'
spec=(src/'rs_base_render_engine.ninja').read_text()
flags=shlex.split(' '.join(s.split(' = ',1)[1] for s in spec.splitlines() if s.startswith(('defines = ','include_dirs = '))))
args=[sdk/'llvm/bin/clang++','--target=aarch64-linux-ohos','--sysroot='+str(sdk/'sysroot'),'-std=c++17','-nostdinc++','-isystem',headers/'libcxx-ohos/include/c++/v1','-isystem',headers/'c++/v1','-fPIC','-O2','-Wno-c++11-narrowing','-fno-rtti','-fno-exceptions','-fvisibility=hidden','-fvisibility-inlines-hidden','-include../../build/config/compiler/force_include_cstdint.h','-I'+str(Path('performance/panther/native-vk/rs').resolve()),*flags]
h=Path('performance/panther/native-vk/rs/video.h').read_text()
(d/'gate.inc').write_text(h[h.index('bool PantherLinearSdr10'):h.index('bool DrawPantherTexture')])
source=Path('tools/graphics/present/rs10_queue.cpp').resolve()
sp.run([*args,'-I'+str(d),'-c',source,'-o',d/'queue.o'],cwd=product,check=True)
PY
headers=$base/prebuilts/clang/ohos/linux-x86_64/llvm/include
sys=$base/out/panther/packages/phone/system/lib64
d=$out/out/panther/diag162.ahotwpad
read -r -a flags <<<"$(head -1 "$d/gpu.ninja"|cut -d' ' -f3-)"
cc=($sdk/llvm/bin/clang --target=aarch64-linux-ohos --sysroot=$sdk/sysroot -O2 -fPIC)
"${cc[@]}" -Iout/p2-present -std=c11 -D_GNU_SOURCE -DQUEUE_PROBE=1 -DHDR_PROBE=1 -DMIN_IMAGES=0 -c "$s/present.c" -o "$q/present.o"
"${cc[@]}" -std=c++17 -nostdinc++ -isystem "$headers/libcxx-ohos/include/c++/v1" -isystem "$headers/c++/v1" -I"$out/third_party/skia/m133" "${flags[@]}" -fno-rtti -fno-exceptions -c "$s/rs10_draw.cpp" -o "$q/draw.o"
"${cc[@]}" -std=c++17 -fno-rtti -fno-exceptions "$s/hdr_buffer.cpp" "$q/queue.o" "$q/present.o" "$q/draw.o" "$q/libpanther_vk.so" "$q/surface.so" "$base/out/panther/commonlibrary/c_utils/libutils.z.so" -lipc_capi -lnative_image -lvulkan -lnative_vsync -lhilog_ndk.z "$d/libskia_canvaskit.z.so" "$sys/chipset-sdk-sp/libc++.so" -o "$q/probe"
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/chipset-sdk-sp/libsurface.z.so' |grep -F "$(LC_ALL=C shasum -a256 "$q/surface.so"|cut -d' ' -f1)"
phone 'sha256sum /system/lib64/libskia_canvaskit.z.so' |grep -F "$(LC_ALL=C shasum -a256 "$d/libskia_canvaskit.z.so"|cut -d' ' -f1)"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/rsqueue.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/rsqueue\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { for f in probe libpanther_vk.so; do test ! -f \$f || unlink \$f; done; cd /; rmdir $dir; }"' EXIT
for f in probe libpanther_vk.so; do
 hdc -t "$serial" file send "$q/$f" "$dir/$f"
 phone "sha256sum $dir/$f"|grep -F "$(LC_ALL=C shasum -a256 "$q/$f"|cut -d' ' -f1)"
done
phone "cd $dir && chmod 700 probe && LD_LIBRARY_PATH=$dir ./probe && echo DONE" >"$q/run.log"
head -6 "$q/run.log"
tail -4 "$q/run.log"
grep -qx DONE "$q/run.log"
grep -qx 'PASS rs10' "$q/run.log"
grep -Fx "importer=$dir/libpanther_vk.so" "$q/run.log"
test "$(grep -Ec '^readback=[0-9]+ delta=[01]$' "$q/run.log")" = 32
for mode in -1 0 1; do
    test "$(grep -c "^mode=$mode " "$q/run.log")" = 32
done
