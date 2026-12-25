#!/bin/bash
# Build a private SDK candidate. Never replace the installed service.
set -euo pipefail
export LC_ALL=C
out=${1:?work directory}
here=$(cd "$(dirname "$0")" && pwd)
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
img=${SYSTEM_IMG:-out/p2-meta/images/system.img}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -B "$here/stage.py" --product panther "${GNSS_HDI_SOURCE:-out/trio2/reference}" "$tmp/staged"
src=$tmp/staged/drivers/peripheral/location/gnss/hdi_service
(cd "$src"; shasum -a256 -c <<'SUM'
6221743ea6d708bb4bffa7a50d383486c60f8083335935094348af7583f237b8  location_vendor_interface.cpp
001eef3dddc760a25dd0386e55cafdfb8aad8da27c41d3d6bba18e68a52c42f8  location_vendor_interface.h
f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5  location_vendor_lib.h
958bed29b09d317c398d63c774eaa2364445d3a450b0abfc1af2959ec074778b  string_utils.cpp
fe19c8c1c1484175dea169df2f22a2018cca44eca9a48b95bfe54c196e1f8ec8  string_utils.h
f0dffc30e7dbdbc06696dfc25b97df4f40c29aff9eaaf54b328f001c1a2b6fcf  gnss_hdf_log.h
SUM
)
libs=()
while read -r hash name; do
    file=$tmp/${name##*/}
    "$debugfs" -R "dump $name $file" "$img"
    test "$(shasum -a256 "$file"|cut -d' ' -f1)" = "$hash"
    libs+=("$file")
done < <(grep -E '/lib(utils.z|c\+\+)\.so$' "$here/../system.sha256"; echo '31c3a33937f655770bb24fea33804a79b33b9d54a34ea114d0e0df3908d8fd1b /system/lib64/libhilog.so'; echo '720c263698deed832b7ceafbd6cce8bece41bfbcb052aefbc794aab5d69423d3 /system/lib/ld-musl-aarch64.so.1')
headers=$(cd "${GNSS_OHOS_HEADERS:-out/p1-preset/live/ohos}" && pwd)
dest=$(cd "$out" && pwd)
(cd "$src"; GNSS_OHOS_HEADERS="$headers" bash "$here/compile.sh" . "$dest/candidate.so" --link "${libs[@]}")
"$sdk/llvm/bin/llvm-readelf" -d "$out/candidate.so" |grep NEEDED
shasum -a256 "$out/candidate.so"
