#!/usr/bin/env bash
# T4-boot-impl: assemble super.img via lpmake and extract real LpMetadata extents
# for the ohos.super.* cmdline geometry contract.
#
#   assemble-super.sh --bundle-dir DIR --out-dir DIR [--raw]
#
# Inputs:  system.img, vendor.img, system_dlkm.img, vendor_dlkm.img in --bundle-dir
# Outputs: super.img (sparse by default, raw with --raw), super-geometry.json
#
# Geometry contract: ohos.super.<part>=<offset_sectors>,<length_sectors>
#   512B sectors, decimal, relative to super block device start.
#   Values extracted from the ACTUAL lpmake-produced LpMetadata (not assumed).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LPMAKE="${LPMAKE:-$REPO_ROOT/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/lpmake}"
SIMG2IMG="${SIMG2IMG:-$REPO_ROOT/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/simg2img}"

BUNDLE_DIR="" OUT_DIR="" RAW=0
die() { echo "assemble-super: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --bundle-dir) BUNDLE_DIR="${2:?}"; shift 2 ;;
    --out-dir) OUT_DIR="${2:?}"; shift 2 ;;
    --raw) RAW=1; shift ;;
    *) die "unknown argument: $1" ;;
  esac
done

[ -n "$BUNDLE_DIR" ] || die "--bundle-dir is required"
[ -n "$OUT_DIR" ] || die "--out-dir is required"
[ -d "$BUNDLE_DIR" ] || die "bundle dir not found: $BUNDLE_DIR"
[ -x "$LPMAKE" ] || die "lpmake not executable: $LPMAKE"
mkdir -p "$OUT_DIR"

# Partition sizes from the FINAL bundle (locked, 4096-aligned).
# These match layout-panther.json max_bytes for super-internal partitions.
SYSTEM_SIZE=2147483648
VENDOR_SIZE=268431360
SYSTEM_DLKM_SIZE=12124160
VENDOR_DLKM_SIZE=47476736
SUPER_CAPACITY=8531214336
GROUP_MAX=8527020032

for f in system.img vendor.img system_dlkm.img vendor_dlkm.img; do
  [ -f "$BUNDLE_DIR/$f" ] || die "missing input: $BUNDLE_DIR/$f"
done

# Verify sizes match expectations (fail-closed on mismatch).
check_size() {
  local actual expected name
  actual=$(stat -c%s "$BUNDLE_DIR/$1" 2>/dev/null || stat -f%z "$BUNDLE_DIR/$1")
  expected=$2; name=$1
  [ "$actual" -eq "$expected" ] || die "$name size $actual != expected $expected"
}
check_size system.img $SYSTEM_SIZE
check_size vendor.img $VENDOR_SIZE
check_size system_dlkm.img $SYSTEM_DLKM_SIZE
check_size vendor_dlkm.img $VENDOR_DLKM_SIZE

# Assemble super.img (sparse for fastboot; --raw for offline parsing).
SPARSE_FLAG="--sparse"
[ "$RAW" -eq 1 ] && SPARSE_FLAG=""

"$LPMAKE" \
  --device-size="$SUPER_CAPACITY" \
  --metadata-size=65536 --metadata-slots=3 \
  --block-size=4096 --alignment=4096 --alignment-offset=4096 \
  --super-name=super $SPARSE_FLAG \
  --group="google_dynamic_partitions_a:$GROUP_MAX" \
  --partition="system_a:readonly:$SYSTEM_SIZE:google_dynamic_partitions_a" \
  --image="system_a=$BUNDLE_DIR/system.img" \
  --partition="vendor_a:readonly:$VENDOR_SIZE:google_dynamic_partitions_a" \
  --image="vendor_a=$BUNDLE_DIR/vendor.img" \
  --partition="system_dlkm_a:readonly:$SYSTEM_DLKM_SIZE:google_dynamic_partitions_a" \
  --image="system_dlkm_a=$BUNDLE_DIR/system_dlkm.img" \
  --partition="vendor_dlkm_a:readonly:$VENDOR_DLKM_SIZE:google_dynamic_partitions_a" \
  --image="vendor_dlkm_a=$BUNDLE_DIR/vendor_dlkm.img" \
  --output="$OUT_DIR/super.img" \
  || die "lpmake failed"

echo "assemble-super: super.img written to $OUT_DIR/super.img"

# For geometry extraction we need a raw image.
RAW_IMG="$OUT_DIR/super.img"
if [ "$RAW" -eq 0 ]; then
  [ -x "$SIMG2IMG" ] || die "simg2img not executable: $SIMG2IMG"
  RAW_IMG="$OUT_DIR/super.raw.img"
  "$SIMG2IMG" "$OUT_DIR/super.img" "$RAW_IMG" || die "simg2img failed"
fi

# Parse LpMetadata from the raw super image and extract extents.
# Output: super-geometry.json with per-partition offset/length in 512B sectors.
# LpMetadata layout (version 10.0, header_size=128):
#   magic(4) major(2) minor(2) header_size(4) header_checksum(32)
#   tables_size(4) tables_checksum(32) -> table descriptors at offset 80
#   partitions/extents/groups/block_devices descriptors (12 bytes each)
#   Table data base = metadata_start + header_size
# Partition entry (52 bytes): name[32] reserved[4] attributes[4]
#   first_extent_index[4] num_extents[4] group_index[4]
# Extent entry (24 bytes): num_sectors[8] target_type[4] target_data[8] target_source[4]
python3 - "$RAW_IMG" "$OUT_DIR/super-geometry.json" <<'PY'
import struct, sys, json, hashlib

# Only read first 1MB - metadata is at the beginning of super
with open(sys.argv[1], "rb") as f:
    data = f.read(1048576)
out_path = sys.argv[2]

LP_GEOMETRY_MAGIC = 0x616C4467
LP_METADATA_MAGIC = 0x414C5030
GEOMETRY_OFFSET = 4096

magic, geo_size = struct.unpack_from("<II", data, GEOMETRY_OFFSET)
assert magic == LP_GEOMETRY_MAGIC, f"bad geometry magic: {magic:#x}"

# Find metadata magic (primary at offset 12288 = 4096 + 2*4096)
mi = data.find(struct.pack("<I", LP_METADATA_MAGIC), GEOMETRY_OFFSET)
assert mi >= 0, "metadata magic not found in first 1MB"

magic, major, minor, header_size = struct.unpack_from("<IHHI", data, mi)
assert magic == LP_METADATA_MAGIC

# M6: verify LpMetadata header/tables SHA256 checksums (fail-closed).
# Layout: magic(4) major(2) minor(2) header_size(4) header_checksum(32)
#         tables_size(4) tables_checksum(32)
# header_checksum = SHA256(header with the checksum field zeroed);
# tables_checksum = SHA256(tables blob of tables_size bytes after header).
assert header_size >= 128, f"bad header_size: {header_size}"
stored_header_sum = data[mi + 12:mi + 44]
tables_size = struct.unpack_from("<I", data, mi + 44)[0]
stored_tables_sum = data[mi + 48:mi + 80]
header = bytearray(data[mi:mi + header_size])
assert len(header) == header_size, "truncated metadata header"
header[12:44] = b"\x00" * 32
calc_header_sum = hashlib.sha256(bytes(header)).digest()
assert calc_header_sum == stored_header_sum, "LpMetadata header checksum mismatch"
tables_blob = data[mi + header_size:mi + header_size + tables_size]
assert len(tables_blob) == tables_size, "truncated metadata tables"
calc_tables_sum = hashlib.sha256(tables_blob).digest()
assert calc_tables_sum == stored_tables_sum, "LpMetadata tables checksum mismatch"

# Table descriptors at offset 80 within metadata header
TABLE_DESC_OFFSET = 80
tables = {}
for i, name in enumerate(("partitions", "extents", "groups", "block_devices")):
    off = TABLE_DESC_OFFSET + i * 12
    if off + 12 > header_size:
        break
    o, n, es = struct.unpack_from("<III", data, mi + off)
    tables[name] = (o, n, es)

base = mi + header_size

# Parse partitions (entry 52B: name[32] reserved[4] attrs[4] fe[4] ne[4] gi[4])
partitions = {}
if "partitions" in tables:
    o, n, es = tables["partitions"]
    for i in range(n):
        e = base + o + i * es
        name = data[e:e+32].split(b"\0")[0].decode()
        attrs, first_extent, num_extents, group_idx = struct.unpack_from("<IIII", data, e + 36)
        partitions[name] = {"first_extent": first_extent, "num_extents": num_extents,
                            "attrs": attrs, "group_index": group_idx}

# Parse extents (entry 24B: num_sectors[8] target_type[4] target_data[8] target_source[4])
extents = []
if "extents" in tables:
    o, n, es = tables["extents"]
    for i in range(n):
        e = base + o + i * es
        num_sectors = struct.unpack_from("<Q", data, e)[0]
        target_type = struct.unpack_from("<I", data, e + 8)[0]
        target_data = struct.unpack_from("<Q", data, e + 12)[0]
        target_source = struct.unpack_from("<I", data, e + 20)[0]
        extents.append({"num_sectors": num_sectors, "target_type": target_type,
                        "target_data": target_data, "target_source": target_source})

# Build geometry for ohos.super.* cmdline contract
geometry = {}
cmdline_parts = []
for pname in ("system_a", "vendor_a", "system_dlkm_a", "vendor_dlkm_a"):
    if pname not in partitions:
        continue
    p = partitions[pname]
    fe, ne = p["first_extent"], p["num_extents"]
    if ne == 0:
        continue
    ext_list = extents[fe:fe+ne]
    pairs = []
    for ext in ext_list:
        assert ext["target_type"] == 0, f"{pname}: non-linear extent type {ext['target_type']}"
        pairs.append(f"{ext['target_data']},{ext['num_sectors']}")
    geometry[pname] = {
        "offset_sectors": ext_list[0]["target_data"],
        "length_sectors": sum(e["num_sectors"] for e in ext_list),
        "extents": [{"offset": e["target_data"], "length": e["num_sectors"]} for e in ext_list],
        "cmdline_value": ";".join(pairs),
    }
    cmdline_parts.append(f"ohos.super.{pname}={';'.join(pairs)}")

result = {
    "metadata_version": f"{major}.{minor}",
    "geometry": geometry,
    "cmdline_fragment": " ".join(cmdline_parts),
}
with open(out_path, "w") as f:
    json.dump(result, f, indent=2)
    f.write("\n")

print(f"assemble-super: geometry extracted for {len(geometry)} partitions")
for pname, g in geometry.items():
    print(f"  ohos.super.{pname}={g['cmdline_value']}")
PY

# Clean up raw intermediate if we created it
if [ "$RAW" -eq 0 ] && [ -f "$OUT_DIR/super.raw.img" ]; then
  rm -f "$OUT_DIR/super.raw.img"
fi

echo "assemble-super: done. Outputs: $OUT_DIR/super.img, $OUT_DIR/super-geometry.json"