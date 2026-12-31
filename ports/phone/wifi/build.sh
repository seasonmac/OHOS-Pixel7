#!/bin/bash
# From the panther Ninja output tree. Only this run's directory is written.
set -euo pipefail
patch=$(realpath "${1:?path to 0077-panther-wifi-history.patch}")
w=$(mktemp -d history.XXXXXXXX)
echo "$w"
ln -s "$(command -v python3)" "$w/python"
export PATH="$PWD/$w:$PWD/../../prebuilts/clang/ohos/linux-x86_64/llvm/bin:$PATH"
export CCACHE_DISABLE=1
base=foundation/communication/wifi
mgr=wifi/services/wifi_standard/wifi_framework/wifi_manage
src=$mgr/wifi_scan
obj=obj/$base/$src
lib=libwifi_manager_service.z.so
for variant in control candidate; do
    d=$w/$variant
    mkdir -p "$d/$src"
    cp "../../$base/$src"/scan_service.{h,cpp} "$d/$src/"
    source=../../$base/$src/scan_service.cpp
    if [[ $variant == candidate ]]; then
        source=$d/$src/scan_service.cpp
        (cd "$d" && patch -p1 --fuzz=0 < "$patch")
    fi
    {
        printf 'pool build_toolchain_link_pool\n  depth = 1\nbuilddir = %s\n' "$d"
        sed -n '/^rule cxx$/,/^rule link$/{ /^rule link$/!p; }
            /^rule solink$/,/^rule solink_module$/{ /^rule solink_module$/!p; }' toolchain.ninja
        echo "subninja $d/scan.ninja"
        sed -e '/^build /{ /: alink /!{ /\/scan_service.o: cxx /!d; }; }' \
            -e '/^  source_.*part = /d' \
            -e "s|$obj/wifi_scan_service/scan_service.o|$d/scan_service.o|g" \
            -e "s|../../$base/$src/scan_service.cpp|$source|g" \
            -e "s|$obj/libwifi_scan_service.a|$d/libwifi_scan_service.a|g" "$obj/wifi_scan_service.ninja" > "$d/scan.ninja"
        sed -e '/^build .*: stamp /d' \
            -e "s|$obj/libwifi_scan_service.a|$d/libwifi_scan_service.a|g" \
            -e "s|communication/wifi/$lib|$d/$lib|g" \
            -e "s|output_dir = communication/wifi|output_dir = $d|" \
            -e "s|thinlto-cache-dir=thinlto-cache|thinlto-cache-dir=$d/cache|" \
            "obj/$base/$mgr/wifi_manager_service.ninja"
    } >"$d/build.ninja"
    ../../prebuilts/build-tools/linux-x86/bin/ninja -f "$d/build.ninja" -j2 "$d/$lib"
    if [[ $variant == control ]]; then
        cmp "$obj/wifi_scan_service/scan_service.o" "$d/scan_service.o"
        cmp "$obj/libwifi_scan_service.a" "$d/libwifi_scan_service.a"
        cmp "communication/wifi/$lib" "$d/$lib"
    fi
    llvm-nm -D --defined-only "$d/$lib" |cut -c18- |sort >"$d/exports"
    sha256sum "$d/$lib"
done
cmp "$w/control/exports" "$w/candidate/exports"
