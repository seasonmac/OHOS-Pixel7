#!/bin/bash
# Run from the original panther out directory with the baseline Ninja inputs.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
w=$(mktemp -d fence.XXXXXXXX)
echo "$w"
ln -s "$(command -v python3)" "$w/python"
export PATH="$PWD/$w:$PWD/../../prebuilts/clang/ohos/linux-x86_64/llvm/bin:$PATH"
clang --target=aarch64-linux-ohos -c "$src/local.S" -o "$w/local.o"
for name in sync_fence surface; do
    lib=lib$name.z.so
    n=obj/foundation/graphic/graphic_surface/$name/$name.ninja
    for variant in control local; do
        d=$w/$variant
        mkdir -p "$d"
        obj=''
        if [ "$variant" = local ]; then obj="$w/local.o"; fi
        {
            printf 'pool build_toolchain_link_pool\n  depth = 1\nbuilddir = %s/%s\n' "$d" "$name"
            sed -n '/^rule solink$/,/^rule solink_module$/{ /^rule solink_module$/!p; }' toolchain.ninja
            sed -e '/^build .*: stamp /d' -e "s|graphic/graphic_surface/$lib|$d/$lib|g" \
                -e "s|output_dir = graphic/graphic_surface|output_dir = $d|" \
                -e "s|thinlto-cache-dir=thinlto-cache|thinlto-cache-dir=$d/cache|" \
                -e "s|: solink |: solink $obj |" "$n"
        } >"$d/$name.ninja"
        ../../prebuilts/build-tools/linux-x86/bin/ninja -f "$d/$name.ninja" -j2
        llvm-nm -D --defined-only "$d/$lib"|cut -c18- |sort >"$d/$name.exports"
        llvm-readelf --dyn-syms "$d/$lib" >"$d/$name.dyn"
        llvm-readelf -r "$d/$lib" >"$d/$name.rel"
    done
    cmp "graphic/graphic_surface/$lib" "$w/control/$lib"
    cmp "$w/control/$name.exports" "$w/local/$name.exports"
    key=_ZN4OHOS9SyncFence13INVALID_FENCEE
    grep -E "GLOBAL +PROTECTED +[0-9]+ $key$" "$w/local/$name.dyn"
    grep -F "$key" "$w/control/$name.rel"
    if grep -F "$key" "$w/local/$name.rel"; then exit 1; fi
    sha256sum "$w/local/$lib"
done
