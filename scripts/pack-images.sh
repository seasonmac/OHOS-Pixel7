#!/usr/bin/env bash
# T4-pack: assemble a panther bundle from one kernel build + one OHOS build,
# validate it offline, and (optionally) publish the release archive.
#
#   pack-images.sh --build-id <id> --layout <layout.json>
#                  [--kernel-dist DIR] [--ohos-dir DIR]
#                  [--ohos-build-id ID] [--ohos-sha256 FILE]
#                  [--allow-unlocked] [--provisional NOTE]
#                  [--out-root DIR] [--release]
#
# Contract (plan task 4):
#   * consumes kernel + OHOS artifacts of the recorded builds, writes
#     out/<id>/bundle/ and out/<id>/bundle/bundle.json with real sizes/hashes
#     computed at pack time (nothing is hardcoded to one OHOS build);
#   * layouts containing OHOS images REQUIRE --ohos-sha256 (published hash
#     list cross-check) so the declared ohos_build_id is verified, not just
#     asserted, and EVERY consumed OHOS anchor must be covered by the list
#     (review N1, symmetric with the kernel locked-record rule); kernel
#     anchors missing from the dist's locked record require
#     explicit --allow-unlocked (loud warning + recorded in the manifest);
#   * derived (assembled) images carry an assembly triplet in the manifest:
#     locked source hash + assembly parameters + product hash;
#   * a failed check never replaces the previous passing bundle and never
#     publishes partial artifacts (staging dir + atomic move);
#   * --release publishes panther-<id>.tar.gz + .sha256 (relative filename
#     only) containing bundle/, bundle/bundle.json and the same-commit
#     scripts/check-bundle.py + scripts/collect-boot.sh; release refuses a
#     dirty scripts/ worktree (checker/archive mismatch guard);
#   * --provisional NOTE marks the WHOLE release as gated on an external
#     review: bundle.json records release_status=provisional + release_note
#     (inside the archive), a PROVISIONAL file lands beside the archive and
#     a loud warning is printed. Distinct from per-image mapping_status.
#     Without --provisional the manifest records release_status=final
#     (repack review M2: the checker echoes the release status either way);
#   * a released build id is frozen WITHIN this --out-root: repacking it is
#     refused. Incremental rebuilds (e.g. boot-fix) allocate a NEW pack build
#     id and may point --ohos-dir/--ohos-build-id at the new OHOS build.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL_DIST="${KERNEL_DIST:-$REPO_ROOT/out/pantah-stock-03/kernel/stock/dist}"
MKBOOTIMG="${MKBOOTIMG:-$REPO_ROOT/.build/pantah-stock/tools/mkbootimg/mkbootimg.py}"
AVBTOOL="${AVBTOOL:-$REPO_ROOT/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool}"
UNPACK_BOOTIMG="${UNPACK_BOOTIMG:-$REPO_ROOT/.build/pantah-stock/tools/mkbootimg/unpack_bootimg.py}"
OUT_ROOT="$REPO_ROOT/out"
BUILD_ID="" LAYOUT="" OHOS_DIR="" OHOS_BUILD_ID="" OHOS_SHA256="" RELEASE=0 ALLOW_UNLOCKED=0 PROVISIONAL_NOTE="" SUPER_GEOMETRY=""

die() { echo "pack-images: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --build-id) BUILD_ID="${2:?}"; shift 2 ;;
    --layout) LAYOUT="${2:?}"; shift 2 ;;
    --kernel-dist) KERNEL_DIST="${2:?}"; shift 2 ;;
    --ohos-dir) OHOS_DIR="${2:?}"; shift 2 ;;
    --ohos-build-id) OHOS_BUILD_ID="${2:?}"; shift 2 ;;
    --ohos-sha256) OHOS_SHA256="${2:?}"; shift 2 ;;
    --allow-unlocked) ALLOW_UNLOCKED=1; shift ;;
    --provisional)
      # Repack review M3: an empty/missing NOTE used to die with a bare
      # bash "${2:?}" parameter error; refuse explicitly with a usage hint.
      if [ $# -lt 2 ] || [ -z "$2" ]; then
        die "--provisional requires a non-empty NOTE. Usage: pack-images.sh --build-id <id> --layout <layout.json> [--kernel-dist DIR] [--ohos-dir DIR] [--ohos-build-id ID] [--ohos-sha256 FILE] [--allow-unlocked] [--provisional NOTE] [--out-root DIR] [--release]"
      fi
      PROVISIONAL_NOTE="$2"; shift 2 ;;
    --super-geometry) SUPER_GEOMETRY="${2:?}"; shift 2 ;;
    --out-root) OUT_ROOT="${2:?}"; shift 2 ;;
    --release) RELEASE=1; shift ;;
    *) die "unknown argument: $1" ;;
  esac
done

[ -n "$BUILD_ID" ] || die "--build-id is required"
[ -n "$LAYOUT" ] || die "--layout is required"
[[ "$BUILD_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "invalid build id: $BUILD_ID"
[ -f "$LAYOUT" ] || die "layout not found: $LAYOUT"
[ -d "$KERNEL_DIST" ] || die "kernel dist not found: $KERNEL_DIST"
[ -f "$MKBOOTIMG" ] || die "mkbootimg not found: $MKBOOTIMG"

DEST="$OUT_ROOT/$BUILD_ID"
ARCHIVE="$DEST/panther-$BUILD_ID.tar.gz"
# Released build ids are frozen; a rebuild must allocate a new number.
[ ! -e "$ARCHIVE" ] || die "build id $BUILD_ID is already released; use a new build id"

python3 - "$LAYOUT" <<'PY' || die "layout schema invalid"
import json, re, sys
layout = json.load(open(sys.argv[1]))
# Same filename rule as the checker: nothing may escape the staging dir.
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
assert layout["schema_version"] == 1, "schema_version must be 1"
assert layout["device"] == "panther", "device must be panther"
assert layout["slot_strategy"]["active_slot"] in ("a", "b")
assert layout["images"], "layout needs images"
cap = layout.get("super_capacity_bytes")
assert type(cap) is int and cap > 0, "super_capacity_bytes is required (positive int)"
for e in layout["images"]:
    for key in ("file", "partition", "slot", "origin", "max_bytes", "mapping_status"):
        assert key in e, f"layout image missing {key}"
    for key in ("file", "source_file", "derived_from"):
        if e.get(key):
            assert NAME.fullmatch(e[key]), f"unsafe {key}: {e[key]!r}"
    assert e["origin"] in ("kernel", "ohos"), f"unknown origin: {e['origin']}"
    assert e["mapping_status"] in ("final", "provisional")
    if e["mapping_status"] == "provisional":
        assert e.get("pending_reason"), f"{e['file']}: provisional needs pending_reason"
    if e["origin"] == "kernel":
        assert e.get("source_file") or e.get("derived_from"), e["file"]
    if e.get("derived_from"):
        assert e.get("source_origin", "kernel") in ("kernel", "ohos"), e["file"]
        if e["partition"] in ("boot", "init_boot", "vendor_kernel_boot"):
            # Lane B device evidence (E13): the bootloader rejects boot-class
            # images without an AVB hash footer; assembly must re-add it.
            avb = e.get("avb")
            assert isinstance(avb, dict), f"{e['file']}: boot-class assembly needs avb params"
            ps = avb.get("partition_size")
            assert type(ps) is int and ps > 0, f"{e['file']}: avb.partition_size required"
            assert e["max_bytes"] >= ps, f"{e['file']}: max_bytes < avb.partition_size"
for m in layout.get("metadata_files", []):
    assert NAME.fullmatch(m), f"unsafe metadata name: {m!r}"
PY

# OHOS build identity must be verified against a published hash list, not
# merely declared: any layout with OHOS images requires --ohos-sha256.
if python3 -c 'import json,sys; sys.exit(0 if any(e["origin"]=="ohos" for e in json.load(open(sys.argv[1]))["images"]) else 1)' "$LAYOUT"; then
  [ -n "$OHOS_SHA256" ] || die "layout contains OHOS images: --ohos-sha256 <published sha256 list> is required to verify the OHOS build identity"
fi

# Review N1: every OHOS anchor the layout consumes must appear in the
# published list (symmetric with the kernel-side locked-record rule);
# a partial list must not silently leave an anchor unverified. Checked
# BEFORE any staging writes so a refusal leaves no output directory.
if [ -n "$OHOS_SHA256" ]; then
  [ -f "$OHOS_SHA256" ] || die "ohos sha256 list not found: $OHOS_SHA256"
  python3 - "$LAYOUT" "$OHOS_SHA256" <<'PY' || die "published sha256 list does not cover all OHOS anchors"
import json, sys
from pathlib import Path
layout = json.loads(Path(sys.argv[1]).read_text())
published = {line.split()[1] for line in Path(sys.argv[2]).read_text().splitlines()
             if len(line.split()) == 2}
anchors = {e.get("derived_from") or e.get("source_file") or e["file"]
           for e in layout["images"] if e["origin"] == "ohos"}
missing = sorted(anchors - published)
if missing:
    raise SystemExit("pack-images: OHOS anchors missing from the published list: "
                     + ", ".join(missing))
PY
fi

STAGING="$DEST/.staging.$$"
mkdir -p "$STAGING/bundle/metadata"
trap 'rm -rf "$STAGING"' EXIT

# Verify the locked kernel artifact hashes before consuming anything.
# The locked record may sit at the build root (out/<build>/boot-artifacts.sha256)
# instead of inside dist/; search dist and its ancestors (bounded).
KERNEL_RECORD=""
_d="$KERNEL_DIST"
for _ in 1 2 3 4 5; do
  if [ -f "$_d/boot-artifacts.sha256" ]; then KERNEL_RECORD="$(realpath "$_d/boot-artifacts.sha256")"; break; fi
  _d="$(dirname "$_d")"
done
if [ -n "$KERNEL_RECORD" ]; then
  (cd "$KERNEL_DIST" && sha256sum -c "$KERNEL_RECORD" >/dev/null) \
    || die "kernel dist fails its locked boot-artifacts.sha256 ($KERNEL_RECORD)"
fi
# Optional cross-check of the OHOS build against its published hash list
# (read-only; e.g. out/panther-images-08-verify/sha256sums.txt).
if [ -n "$OHOS_SHA256" ]; then
  [ -n "$OHOS_DIR" ] || die "--ohos-sha256 requires --ohos-dir"
  [ -f "$OHOS_SHA256" ] || die "ohos sha256 list not found: $OHOS_SHA256"
  OHOS_SHA256="$(realpath "$OHOS_SHA256")"
  (cd "$OHOS_DIR" && sha256sum -c "$OHOS_SHA256" >/dev/null) \
    || die "OHOS artifacts fail the provided sha256 list"
fi

# Copy/assemble every mapped image into the staging bundle.
# '|' is non-whitespace IFS: empty fields are preserved (tab would collapse).
# Lane B device evidence (task-2probe-report root cause A / E13): mkbootimg
# strips the AVB hash footer and the Pixel bootloader refuses to boot
# footer-less boot-class images; re-add it with the stock partition size and
# stock salt (unsigned SHA256; bootloader unlocked, E13 proved bootable).
add_avb_footer() { # file partition_name partition_size salt
  local f="$1" pname="$2" psize="$3" salt="$4"
  [ -x "$AVBTOOL" ] || die "avbtool not executable: $AVBTOOL"
  set -- --image "$STAGING/bundle/$f" --partition_name "$pname" --partition_size "$psize"
  [ -z "$salt" ] || set -- "$@" --salt "$salt"
  "$AVBTOOL" add_hash_footer "$@" >/dev/null || die "$f: avbtool add_hash_footer failed"
}
while IFS='|' read -r file origin src derived srcorigin partition avbsize avbsalt asmmode cmdline_base; do
  case "$origin" in
    kernel)
      if [ -n "$derived" ]; then
        [ -f "$KERNEL_DIST/$derived" ] || die "missing kernel artifact: $derived"
        if [ "$asmmode" = "boot_cmdline" ]; then
          # T4: boot cmdline repack — unpack source boot to extract kernel,
          # inject OHOS cmdline (+ geometry from --super-geometry), repack v4.
          _unpack_tmp=$(mktemp -d)
          python3 "$UNPACK_BOOTIMG" --boot_img "$KERNEL_DIST/$derived" --out "$_unpack_tmp" >/dev/null \
            || die "$file: unpack_bootimg failed"
          _cmdline="$cmdline_base"
          if [ -n "$SUPER_GEOMETRY" ] && [ -f "$SUPER_GEOMETRY" ]; then
            _geo_frag=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['cmdline_fragment'])" "$SUPER_GEOMETRY") \
              || die "super-geometry parse failed"
            _cmdline="$_cmdline $_geo_frag"
          fi
          python3 "$MKBOOTIMG" --header_version 4 \
            --kernel "$_unpack_tmp/kernel" --cmdline "$_cmdline" \
            --output "$STAGING/bundle/$file" >/dev/null \
            || die "$file: mkbootimg repack failed"
          rm -rf "$_unpack_tmp"
        else
          # Assembly only (no full build): wrap the locked generic ramdisk
          # into a header-v4 init_boot image, then restore the AVB footer.
          python3 "$MKBOOTIMG" --header_version 4 \
            --ramdisk "$KERNEL_DIST/$derived" --output "$STAGING/bundle/$file" >/dev/null
        fi
        [ -n "$avbsize" ] || die "$file: assembled boot image needs avb.partition_size"
        add_avb_footer "$file" "$partition" "$avbsize" "$avbsalt"
      else
        [ -f "$KERNEL_DIST/$src" ] || die "missing kernel artifact: $src"
        cp "$KERNEL_DIST/$src" "$STAGING/bundle/$file"
      fi
      ;;
    ohos)
      [ -n "$OHOS_DIR" ] || die "--ohos-dir is required for OHOS images"
      if [ -n "$derived" ]; then
        [ "$srcorigin" = "ohos" ] || die "$file: derived OHOS image needs source_origin=ohos"
        [ -f "$OHOS_DIR/$derived" ] || die "missing OHOS artifact: $OHOS_DIR/$derived"
        python3 "$MKBOOTIMG" --header_version 4 \
          --ramdisk "$OHOS_DIR/$derived" --output "$STAGING/bundle/$file" >/dev/null
        [ -n "$avbsize" ] || die "$file: assembled boot image needs avb.partition_size"
        add_avb_footer "$file" "$partition" "$avbsize" "$avbsalt"
      else
        srcfile="${src:-$file}"
        [ -f "$OHOS_DIR/$srcfile" ] || die "missing OHOS artifact: $OHOS_DIR/$srcfile"
        cp "$OHOS_DIR/$srcfile" "$STAGING/bundle/$file"
      fi
      ;;
    *) die "unknown origin: $origin" ;;
  esac
done < <(python3 - "$LAYOUT" <<'PY'
import json, sys
layout = json.load(open(sys.argv[1]))
for e in layout["images"]:
    avb = e.get("avb", {})
    asm = e.get("assembly", {})
    print("|".join([e["file"], e["origin"], e.get("source_file", ""),
                    e.get("derived_from", ""), e.get("source_origin", "kernel"),
                    e["partition"], str(avb.get("partition_size", "")),
                    avb.get("salt", ""), asm.get("mode", ""),
                    asm.get("cmdline_base", "")]))
PY
)

# Module load lists / blocklists / insmod cfg travel with the bundle so the
# checker can reject mixed module groups offline.
while IFS= read -r meta; do
  [ -f "$KERNEL_DIST/$meta" ] || die "missing kernel metadata: $meta"
  cp "$KERNEL_DIST/$meta" "$STAGING/bundle/metadata/$meta"
done < <(python3 -c 'import json,sys; [print(m) for m in json.load(open(sys.argv[1])).get("metadata_files", [])]' "$LAYOUT")

# T4: generate vbmeta with flags=3 (disable-verity + disable-verification).
# Included descriptors from boot/init_boot bind the unsigned hash footers.
if python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("vbmeta") else 1)' "$LAYOUT"; then
  VBMETA_FLAGS=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["vbmeta"]["flags"])' "$LAYOUT")
  VBMETA_PSIZE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["vbmeta"]["partition_size"])' "$LAYOUT")
  VBMETA_ARGS=(--flags "$VBMETA_FLAGS" --algorithm NONE --padding_size "$VBMETA_PSIZE")
  for _img in boot.img init_boot.img; do
    [ -f "$STAGING/bundle/$_img" ] && VBMETA_ARGS+=(--include_descriptors_from_image "$STAGING/bundle/$_img")
  done
  "$AVBTOOL" make_vbmeta_image "${VBMETA_ARGS[@]}" \
    --output "$STAGING/bundle/vbmeta.img" >/dev/null \
    || die "vbmeta generation failed"
  echo "pack-images: vbmeta.img generated (flags=$VBMETA_FLAGS)"
fi

PORT_COMMIT="$(git -C "$REPO_ROOT" rev-parse HEAD)"

python3 - "$LAYOUT" "$STAGING/bundle" "$BUILD_ID" "$KERNEL_DIST" "$PORT_COMMIT" \
        "$OHOS_DIR" "$OHOS_BUILD_ID" "$ALLOW_UNLOCKED" "$KERNEL_RECORD" \
        "$PROVISIONAL_NOTE" "$SUPER_GEOMETRY" <<'PY'
import hashlib, json, sys
from pathlib import Path

(layout_path, bundle_dir, build_id, dist, port_commit,
 ohos_dir, ohos_build_id_override, allow_unlocked, record_path,
 provisional_note, super_geometry_path) = sys.argv[1:12]
layout = json.loads(Path(layout_path).read_text())
bundle_dir, dist = Path(bundle_dir), Path(dist)
ohos_dir = Path(ohos_dir) if ohos_dir else None

def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()

# Locked source hashes: prefer the build's own boot-artifacts.sha256 record
# (found in dist/ or at the build root by the caller).
locked = {}
if record_path:
    for line in Path(record_path).read_text().splitlines():
        sha, name = line.split()
        locked[name] = sha
unlocked = []
for e in layout["images"]:
    if e["origin"] == "kernel":
        anchor = e.get("derived_from") or e.get("source_file")
        if anchor and anchor not in locked:
            if allow_unlocked != "1":
                raise SystemExit(
                    f"pack-images: kernel anchor {anchor!r} is not in the dist's "
                    "locked boot-artifacts.sha256 record; pass --allow-unlocked "
                    "to explicitly accept an unlocked source")
            print(f"pack-images: WARNING: kernel anchor {anchor!r} is NOT in the "
                  "dist locked record; auto-locking from current content "
                  "(--allow-unlocked)", file=sys.stderr)
            unlocked.append(anchor)
            locked[anchor] = digest(dist / anchor)

# OHOS source hashes are computed from the consumed build at pack time;
# nothing is pinned to a specific OHOS build number.
ohos_locked = {}
ohos_images = [e for e in layout["images"] if e["origin"] == "ohos"]
if ohos_images:
    assert ohos_dir, "ohos images require --ohos-dir"
    for e in ohos_images:
        anchor = e.get("derived_from") or e.get("source_file") or e["file"]
        if anchor not in ohos_locked:
            ohos_locked[anchor] = digest(ohos_dir / anchor)

images = []
for e in layout["images"]:
    path = bundle_dir / e["file"]
    entry = {
        "file": e["file"],
        "partition": e["partition"],
        "slot": e["slot"],
        "origin": e["origin"],
        "size_bytes": path.stat().st_size,
        "max_bytes": e["max_bytes"],
        "sha256": digest(path),
        "mapping_status": e["mapping_status"],
    }
    if e.get("pending_reason"):
        entry["pending_reason"] = e["pending_reason"]
    if e["origin"] == "kernel":
        entry["kernel_build_id"] = layout["kernel_build_id"]
        if e.get("derived_from"):
            entry["derived_from"] = e["derived_from"]
            params = dict(e.get("assembly", {"tool": "mkbootimg", "header_version": 4}))
            if e.get("avb"):
                params["avb"] = e["avb"]
            # T4: bind the injected super geometry into the assembly record so
            # the build lane can reproduce the exact cmdline (contract: the
            # fragment comes from assemble-super.sh's real LpMetadata extents).
            if params.get("mode") == "boot_cmdline" and super_geometry_path:
                geo = json.loads(Path(super_geometry_path).read_text())
                params["cmdline_geometry"] = geo["cmdline_fragment"]
                params["super_geometry_sha256"] = digest(Path(super_geometry_path))
            entry["assembly"] = dict(params,
                                     source_sha256=locked[e["derived_from"]],
                                     product_sha256=entry["sha256"])
            entry["content_binding"] = "assembly-triplet"
        else:
            entry["source_file"] = e["source_file"]
            entry["content_binding"] = "locked-source-hash"
    elif e["origin"] == "ohos":
        entry["ohos_build_id"] = ohos_build_id_override or layout["ohos_build_id"]
        if e.get("derived_from"):
            entry["derived_from"] = e["derived_from"]
            params = dict(e.get("assembly", {"tool": "mkbootimg", "header_version": 4}))
            if e.get("avb"):
                params["avb"] = e["avb"]
            entry["assembly"] = dict(params,
                                     source_sha256=ohos_locked[e["derived_from"]],
                                     product_sha256=entry["sha256"])
            # Offline check cannot re-assemble: the triplet binds source +
            # parameters + product hash; content equivalence needs on-device
            # verification (docs/layout-panther.md).
            entry["content_binding"] = "assembly-triplet"
        else:
            entry["source_file"] = e.get("source_file") or e["file"]
            entry["content_binding"] = "locked-source-hash"
    images.append(entry)

metadata = []
for name in layout.get("metadata_files", []):
    path = bundle_dir / "metadata" / name
    metadata.append({
        "file": name,
        "kernel_build_id": layout["kernel_build_id"],
        "size_bytes": path.stat().st_size,
        "sha256": digest(path),
    })

# T4: vbmeta entry in manifest (generated, not from kernel/ohos source)
vbmeta_cfg = layout.get("vbmeta")
if vbmeta_cfg and (bundle_dir / "vbmeta.img").exists():
    vpath = bundle_dir / "vbmeta.img"
    images.append({
        "file": "vbmeta.img",
        "partition": "vbmeta",
        "slot": layout["slot_strategy"]["active_slot"],
        "origin": "generated",
        "size_bytes": vpath.stat().st_size,
        "max_bytes": vbmeta_cfg["partition_size"],
        "sha256": digest(vpath),
        "mapping_status": "final",
        "content_binding": "generation-params",
        "generation": {"tool": "avbtool", "flags": vbmeta_cfg["flags"],
                       "algorithm": "NONE", "partition_size": vbmeta_cfg["partition_size"]},
    })

pending = list(layout.get("pending_artifacts", []))
pending += [{"item": e["file"], "reason": e["pending_reason"]}
            for e in layout["images"] if e["mapping_status"] == "provisional"]

kernel_source = dict(layout["kernel_source"], artifact_sha256=locked)
if unlocked:
    kernel_source["unlocked_anchors"] = sorted(set(unlocked))

bundle = {
    "schema_version": 1,
    "product": layout["device"],
    "build_id": build_id,
    "port_commit": port_commit,
    "kernel_build_id": layout["kernel_build_id"],
    "kernel_source": kernel_source,
    "slot_strategy": layout["slot_strategy"],
    "images": images,
    "metadata_files": metadata,
    "pending": pending,
}
if ohos_images:
    bundle["ohos_build_id"] = ohos_build_id_override or layout["ohos_build_id"]
    bundle["ohos_source"] = {"build_id": bundle["ohos_build_id"],
                             "artifact_sha256": ohos_locked}
if layout.get("super_capacity_bytes"):
    bundle["super_capacity_bytes"] = layout["super_capacity_bytes"]
if provisional_note:
    # Release-level gating (distinct from per-image mapping_status): the
    # note travels INSIDE the archive so consumers see it after unpack.
    bundle["release_status"] = "provisional"
    bundle["release_note"] = provisional_note
else:
    # Repack review M2: a non-provisional pack is a FINAL release; record
    # the status explicitly so the checker can echo it to consumers.
    bundle["release_status"] = "final"
(bundle_dir / "bundle.json").write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n")
PY

# Offline check on staging. Failure keeps any previous passing bundle intact.
python3 "$REPO_ROOT/scripts/check-bundle.py" --bundle "$STAGING/bundle/bundle.json" \
  || die "offline check failed; previous bundle (if any) kept, nothing published"

mkdir -p "$DEST"
# Two-step swap: the no-bundle window between the two mv's is crash-recoverable
# via bundle.old (documented limitation; a single renameat2 exchange is not
# available in portable bash).
if [ -d "$DEST/bundle" ]; then
  rm -rf "$DEST/bundle.old"
  mv "$DEST/bundle" "$DEST/bundle.old"
fi
mv "$STAGING/bundle" "$DEST/bundle"
rm -rf "$DEST/bundle.old"
echo "pack-images: bundle ready at $DEST/bundle"

if [ "$RELEASE" -eq 1 ]; then
  # The archive ships HEAD scripts: refuse to publish if the working-tree
  # scripts/ (used for validation) differs from HEAD (checker/archive skew).
  git -C "$REPO_ROOT" diff --quiet HEAD -- scripts/ \
    || die "scripts/ has uncommitted changes; commit before --release (archive ships HEAD scripts)"
  # Re-check the final bundle, then archive bundle/ + the same-commit scripts.
  python3 "$REPO_ROOT/scripts/check-bundle.py" --bundle "$DEST/bundle/bundle.json" \
    || die "final check failed; archive not published"
  mkdir -p "$DEST/scripts"
  git -C "$REPO_ROOT" show HEAD:scripts/check-bundle.py > "$DEST/scripts/check-bundle.py"
  git -C "$REPO_ROOT" show HEAD:scripts/collect-boot.sh > "$DEST/scripts/collect-boot.sh"
  tar -czf "$ARCHIVE.tmp" -C "$DEST" bundle scripts
  gzip -t "$ARCHIVE.tmp" || die "archive corrupt; not published"
  # Hash BEFORE moving anything into place: a crash can never leave a
  # published archive without its checksum list. sha256sum runs inside the
  # build dir so the list holds a relative filename only.
  (cd "$DEST" && sha256sum "panther-$BUILD_ID.tar.gz.tmp" \
     | sed "s/panther-$BUILD_ID.tar.gz.tmp/panther-$BUILD_ID.tar.gz/" \
     > "panther-$BUILD_ID.tar.gz.sha256.tmp")
  # Review N2: land the .sha256 BEFORE the final archive name exists. A
  # crash in between leaves a checksum list without its archive, which
  # fails 'sha256sum -c' loudly; the reverse order could leave a published
  # archive without its checksum list.
  mv "$DEST/panther-$BUILD_ID.tar.gz.sha256.tmp" "$DEST/panther-$BUILD_ID.tar.gz.sha256"
  mv "$ARCHIVE.tmp" "$ARCHIVE"
  if ! (cd "$DEST" && sha256sum -c "panther-$BUILD_ID.tar.gz.sha256"); then
    rm -f "$ARCHIVE" "$DEST/panther-$BUILD_ID.tar.gz.sha256"
    die "archive self-check failed; published files rolled back"
  fi
  if [ -n "$PROVISIONAL_NOTE" ]; then
    printf 'PROVISIONAL release: %s\n%s\n\nDo NOT flash until the gating review closes.\n' \
      "$BUILD_ID" "$PROVISIONAL_NOTE" > "$DEST/PROVISIONAL"
    echo "pack-images: WARNING: release $BUILD_ID is PROVISIONAL: $PROVISIONAL_NOTE" >&2
  fi
  echo "pack-images: released $ARCHIVE"
  echo "pack-images: consumers must run 'sha256sum -c' BEFORE 'tar -xzf';"
  echo "pack-images: a truncated archive fails the hash step and is never unpacked."
fi
