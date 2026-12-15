#!/usr/bin/env bash
# T4-pack end-to-end tests. One command runs everything:
#   bash tests/test_pack_bundle.sh
# Covers: checker unit tests, real kernel dist + REAL OHOS images
# (panther-images-08 content, PINNED to a locked snapshot restored from the
# released r2 archive — review fix1 follow-up observation 2: the live build
# dir drifts across lanes; env overrides still win) pack->check,
# locked-tool re-verification,
# release archive flow (lightweight fake dist), the five bad-input classes
# (non-zero exit), review regressions I1-I5 / M1 / M4 / N1 / N2 / N4,
# follow-up O1 (footer major==1, unit) / O2 (fixture pinning) / --provisional,
# repack review M1 (reuse re-anchor to locked r2, fail-closed) / M2 (checker
# echoes release_status/release_note) / M3 (empty --provisional note dies
# with usage),
# truncated-archive rejection BEFORE unpack, released-id freeze, rebuild
# with a new OHOS build id, and "failed pack keeps the previous passing
# bundle" via a real failure on an UNRELEASED id.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
KERNEL_DIST="${KERNEL_DIST:-$ROOT/out/pantah-stock-03/kernel/stock/dist}"
MKBOOTIMG_DIR="${MKBOOTIMG_DIR:-$ROOT/.build/pantah-stock/tools/mkbootimg}"
AVBTOOL="${AVBTOOL:-$ROOT/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool}"
LAYOUT=tests/fixtures/layout-panther.json

# Observation 2 (review fix1 follow-up): default OHOS fixtures are PINNED to
# a locked snapshot restored from the released r2 archive (sha256-verified
# BEFORE unpack, same consumer rule as docs section 6). The live build dir
# (.build/.../images) is rebuilt in place by other lanes and must not be the
# default. Env overrides OHOS_IMAGES_DIR / OHOS_SHA256_LIST still win.
R2_DIR="$ROOT/out/panther-images-08-r2"
SNAPSHOT_DIR="${T4PACK_SNAPSHOT_DIR:-$ROOT/out/t4pack-fixture-snapshot}"
# Repack review M1: the REUSE path must re-anchor the snapshot to the locked
# r2 identity before trusting it. The r2 tar's .sha256 sidecar is the locked
# value source: verify the archive first (verify-before-unpack, same rule as
# the rebuild path), then compare the snapshot's pinned hashes AND its
# manifest copy against the released bundle.json inside the verified tar.
# A consistent tamper (image + list + manifest updated together, review probe
# B7c) passes the self-check but must fail closed here — never silently reuse.
reanchor_snapshot() {
  local archive="$R2_DIR/panther-panther-images-08-r2.tar.gz"
  [ -f "$archive" ] || { echo "r2 release archive missing: $archive (cannot re-anchor snapshot)" >&2; exit 1; }
  (cd "$R2_DIR" && sha256sum -c "panther-panther-images-08-r2.tar.gz.sha256" >/dev/null) \
    || { echo "r2 archive fails its sha256 list; refusing to reuse snapshot (re-anchor failed)" >&2; exit 1; }
  local tmp
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/t4pack-reanchor.XXXXXX")"
  tar -xzf "$archive" -C "$tmp" --occurrence=1 bundle/bundle.json \
    || { rm -rf "$tmp"; echo "cannot extract released r2 manifest (re-anchor failed)" >&2; exit 1; }
  python3 - "$tmp/bundle/bundle.json" "$SNAPSHOT_DIR" <<'PY' || { rm -rf "$tmp"; exit 1; }
import json, sys
from pathlib import Path
released = json.loads(Path(sys.argv[1]).read_text())
snap = Path(sys.argv[2])
locked = released["ohos_source"]["artifact_sha256"]
names = ("system.img", "vendor.img", "userdata.img", "ramdisk.img")
pinned = {}
for line in (snap / "sha256sums.txt").read_text().splitlines():
    sha, name = line.split()
    pinned[name] = sha
for n in names:
    assert pinned.get(n) == locked[n], \
        f"{n}: snapshot hash does not match the locked r2 hash (re-anchor failed)"
sb = json.loads((snap / "bundle.json").read_text())
for n in names:
    assert sb["ohos_source"]["artifact_sha256"][n] == locked[n], \
        f"{n}: snapshot manifest does not match the locked r2 manifest (re-anchor failed)"
PY
  rm -rf "$tmp"
}
ensure_snapshot() {
  if [ -f "$SNAPSHOT_DIR/sha256sums.txt" ] \
     && (cd "$SNAPSHOT_DIR/images" \
         && sha256sum -c "$SNAPSHOT_DIR/sha256sums.txt" >/dev/null 2>&1); then
    reanchor_snapshot
    return 0
  fi
  local archive="$R2_DIR/panther-panther-images-08-r2.tar.gz"
  [ -f "$archive" ] || { echo "r2 release archive missing: $archive (cannot pin fixtures)" >&2; exit 1; }
  (cd "$R2_DIR" && sha256sum -c "panther-panther-images-08-r2.tar.gz.sha256" >/dev/null) \
    || { echo "r2 archive fails its sha256 list; refusing to pin fixtures" >&2; exit 1; }
  local tmp="$SNAPSHOT_DIR.tmp.$$"
  rm -rf "$tmp"; mkdir -p "$tmp/images"
  tar -xzf "$archive" -C "$tmp" \
    bundle/bundle.json bundle/system.img bundle/vendor.img \
    bundle/userdata.img bundle/init_boot.img \
    || { rm -rf "$tmp"; exit 1; }
  python3 - "$tmp" "$MKBOOTIMG_DIR" <<'PY' || { rm -rf "$tmp"; exit 1; }
import hashlib, json, shutil, subprocess, sys
from pathlib import Path
tmp, mkdir = Path(sys.argv[1]), Path(sys.argv[2])
bundle_dir, images = tmp / "bundle", tmp / "images"
b = json.loads((bundle_dir / "bundle.json").read_text())
locked = b["ohos_source"]["artifact_sha256"]
def digest(p):
    with p.open("rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()
# Direct-copy OHOS images: verify against the RELEASED manifest, then pin.
for name in ("system.img", "vendor.img", "userdata.img"):
    assert digest(bundle_dir / name) == locked[name], f"{name}: snapshot hash mismatch"
    shutil.move(str(bundle_dir / name), str(images / name))
# ramdisk.img is not shipped in the bundle (only the assembled init_boot):
# recover it byte-exactly with the locked unpack tool and verify against the
# locked assembly source hash recorded in the released manifest.
out = tmp / "unpack"; out.mkdir()
subprocess.run([sys.executable, str(mkdir / "unpack_bootimg.py"),
                "--boot_img", str(bundle_dir / "init_boot.img"),
                "--out", str(out)], check=True, capture_output=True)
assert digest(out / "ramdisk") == locked["ramdisk.img"], "recovered ramdisk hash mismatch"
shutil.move(str(out / "ramdisk"), str(images / "ramdisk.img"))
# The pinned sha256 list comes from the LOCKED manifest hashes, not from
# re-measuring: the snapshot stays anchored to the released r2 identity.
(tmp / "sha256sums.txt").write_text("".join(
    f"{locked[n]}  {n}\n"
    for n in ("system.img", "vendor.img", "userdata.img", "ramdisk.img")))
shutil.move(str(bundle_dir / "bundle.json"), str(tmp / "bundle.json"))
PY
  rm -rf "$tmp/bundle" "$tmp/unpack"
  rm -rf "$SNAPSHOT_DIR"
  mv "$tmp" "$SNAPSHOT_DIR"
  echo "fixture snapshot pinned from released r2 archive: $SNAPSHOT_DIR"
}
if [ -n "${OHOS_IMAGES_DIR:-}" ]; then
  OHOS_DIR="$OHOS_IMAGES_DIR"
  OHOS_SHA_LIST="${OHOS_SHA256_LIST:-$ROOT/out/panther-images-08-verify/sha256sums.txt}"
else
  ensure_snapshot
  OHOS_DIR="$SNAPSHOT_DIR/images"
  OHOS_SHA_LIST="${OHOS_SHA256_LIST:-$SNAPSHOT_DIR/sha256sums.txt}"
fi
WORK="$(mktemp -d "${TMPDIR:-/tmp}/t4pack.XXXXXX")"
trap 'if [ -f "$WORK/check-bundle.py.orig" ]; then cp "$WORK/check-bundle.py.orig" "$ROOT/scripts/check-bundle.py"; fi; rm -rf "$WORK"' EXIT
PASS=0 FAIL=0
ok()   { echo "PASS: $1"; PASS=$((PASS+1)); }
bad()  { echo "FAIL: $1"; FAIL=$((FAIL+1)); }

# Observation 2 regression: without env overrides the default fixtures must
# come from the locked r2 snapshot, never from the live build dir.
if [ -z "${OHOS_IMAGES_DIR:-}" ]; then
  [ "$OHOS_DIR" = "$SNAPSHOT_DIR/images" ] \
    && ok "O2: default fixtures pinned to locked r2 snapshot (drift-immune)" \
    || bad "O2 fixture pinning"
fi

# Repack review M1 regression: the snapshot REUSE path re-anchors to the
# locked r2 identity (fail-closed). Probes run the fixture-selection fragment
# in a sandbox ROOT (review B-series technique); the real r2 archive and the
# pinned snapshot are only ever read. Images are symlinked read-only; the
# tamper probe copies ramdisk.img so the pinned snapshot is never modified.
if [ -z "${OHOS_IMAGES_DIR:-}" ]; then
  M1SB="$WORK/m1-sandbox"; mkdir -p "$M1SB/tests" "$M1SB/out"
  sed '/^WORK=/,$d' "$ROOT/tests/test_pack_bundle.sh" > "$M1SB/tests/fixture-select.sh"
  ln -s "$ROOT/out/panther-images-08-r2" "$M1SB/out/panther-images-08-r2"
  m1_snapshot() { # $1 = dest dir; copy lists, symlink images (read-only)
    mkdir -p "$1/images"
    cp "$SNAPSHOT_DIR/sha256sums.txt" "$SNAPSHOT_DIR/bundle.json" "$1/"
    local n
    for n in system.img vendor.img userdata.img ramdisk.img; do
      ln -s "$SNAPSHOT_DIR/images/$n" "$1/images/$n"
    done
  }
  # M1a: intact snapshot + valid r2 -> reuse passes the re-anchor.
  M1OK="$WORK/m1-snap-ok"; m1_snapshot "$M1OK"
  T4PACK_SNAPSHOT_DIR="$M1OK" bash "$M1SB/tests/fixture-select.sh" >"$WORK/m1a.log" 2>&1 \
    && ok "M1: intact snapshot reuse re-anchors to locked r2 hashes" \
    || bad "M1 intact reuse rejected: $(cat "$WORK/m1a.log")"
  # M1b: consistent tamper (ramdisk byte flip + list + manifest updated
  # together, review probe B7c) passes the self-check but must fail closed.
  M1T="$WORK/m1-snap-tamper"; m1_snapshot "$M1T"
  rm "$M1T/images/ramdisk.img"
  cp "$SNAPSHOT_DIR/images/ramdisk.img" "$M1T/images/ramdisk.img"
  python3 - "$M1T" <<'PY'
import hashlib, json, sys
from pathlib import Path
snap = Path(sys.argv[1])
p = snap / "images" / "ramdisk.img"
data = bytearray(p.read_bytes()); data[0] ^= 0xFF
p.write_bytes(data)
sha = hashlib.sha256(data).hexdigest()
lines = (snap / "sha256sums.txt").read_text().splitlines()
(snap / "sha256sums.txt").write_text("".join(
    (f"{sha}  ramdisk.img" if l.endswith("  ramdisk.img") else l) + "\n"
    for l in lines))
b = json.loads((snap / "bundle.json").read_text())
b["ohos_source"]["artifact_sha256"]["ramdisk.img"] = sha
(snap / "bundle.json").write_text(json.dumps(b))
PY
  if T4PACK_SNAPSHOT_DIR="$M1T" bash "$M1SB/tests/fixture-select.sh" >"$WORK/m1b.log" 2>&1; then
    bad "M1 consistently tampered snapshot was reused"
  else
    grep -q "re-anchor failed" "$WORK/m1b.log" \
      && ok "M1: consistently tampered reuse snapshot refused (fail-closed)" \
      || bad "M1 wrong refusal reason: $(cat "$WORK/m1b.log")"
  fi
  # M1c: r2 archive missing at reuse time -> fail closed (no silent reuse).
  M1SB2="$WORK/m1-sandbox-nor2"; mkdir -p "$M1SB2/tests" "$M1SB2/out"
  cp "$M1SB/tests/fixture-select.sh" "$M1SB2/tests/"
  if T4PACK_SNAPSHOT_DIR="$M1OK" bash "$M1SB2/tests/fixture-select.sh" >"$WORK/m1c.log" 2>&1; then
    bad "M1 snapshot reused without the r2 archive"
  else
    grep -q "cannot re-anchor" "$WORK/m1c.log" \
      && ok "M1: reuse without r2 archive refused (fail-closed)" \
      || bad "M1 missing-r2 wrong reason"
  fi
  # M1d: r2 archive corrupt (sidecar intact) at reuse time -> fail closed.
  M1SB3="$WORK/m1-sandbox-badr2"; mkdir -p "$M1SB3/tests" "$M1SB3/out/panther-images-08-r2"
  cp "$M1SB/tests/fixture-select.sh" "$M1SB3/tests/"
  head -c 4096 "$ROOT/out/panther-images-08-r2/panther-panther-images-08-r2.tar.gz" \
    > "$M1SB3/out/panther-images-08-r2/panther-panther-images-08-r2.tar.gz"
  cp "$ROOT/out/panther-images-08-r2/panther-panther-images-08-r2.tar.gz.sha256" \
    "$M1SB3/out/panther-images-08-r2/"
  if T4PACK_SNAPSHOT_DIR="$M1OK" bash "$M1SB3/tests/fixture-select.sh" >"$WORK/m1d.log" 2>&1; then
    bad "M1 snapshot reused against a corrupt r2 archive"
  else
    grep -q "re-anchor failed" "$WORK/m1d.log" \
      && ok "M1: reuse against corrupt r2 archive refused (verify-before-trust)" \
      || bad "M1 corrupt-r2 wrong reason"
  fi
  # M1e (review B8 semantics preserved): env overrides still win and bypass
  # the snapshot path entirely, even with a corrupt r2 present.
  OHOS_IMAGES_DIR="$SNAPSHOT_DIR/images" OHOS_SHA256_LIST="$SNAPSHOT_DIR/sha256sums.txt" \
    T4PACK_SNAPSHOT_DIR="$M1T" bash "$M1SB3/tests/fixture-select.sh" >"$WORK/m1e.log" 2>&1 \
    && ok "M1: env override bypasses snapshot re-anchor (B8 semantics preserved)" \
    || bad "M1 env override no longer wins"
fi

# Repack review M3: --provisional "" (and a missing NOTE) must die with an
# explicit message + usage hint, not a bare bash parameter error.
if bash scripts/pack-images.sh --build-id "m3-$$" --layout "$LAYOUT" --provisional "" \
     >"$WORK/m3a.log" 2>&1; then
  bad "M3 empty --provisional note accepted"
else
  grep -q -- "--provisional requires a non-empty NOTE" "$WORK/m3a.log" \
    && grep -q "Usage:" "$WORK/m3a.log" \
    && ok "M3: empty --provisional note dies with explicit message + usage" \
    || bad "M3 wrong refusal: $(cat "$WORK/m3a.log")"
fi
if bash scripts/pack-images.sh --build-id "m3b-$$" --layout "$LAYOUT" --provisional \
     >"$WORK/m3b.log" 2>&1; then
  bad "M3 missing --provisional note accepted"
else
  grep -q -- "--provisional requires a non-empty NOTE" "$WORK/m3b.log" \
    && ok "M3: missing --provisional note dies with explicit message" \
    || bad "M3 missing-note wrong refusal"
fi
[ ! -e "$WORK/out/m3-$$" ] && ok "M3: no output leftovers from refused packs" || bad "M3 leftovers"

# Deterministic init_boot assembly with the locked tools (mkbootimg v4 +
# stock-parameter AVB hash footer, params read from the layout fixture).
# Byte-identical to what pack-images.sh produces; used by §2b (review N4:
# fresh re-assembly from the locked ramdisk must cmp equal to the packed
# artifact) and by the §4 tamper probes.
assemble_init_boot() { # $1 = ramdisk path, $2 = output path
  python3 "$MKBOOTIMG_DIR/mkbootimg.py" --header_version 4 \
    --ramdisk "$1" --output "$2"
  local ps salt
  read -r ps salt < <(python3 -c 'import json,sys; e=next(x for x in json.load(open(sys.argv[1]))["images"] if x["file"]=="init_boot.img"); print(e["avb"]["partition_size"], e["avb"]["salt"])' "$LAYOUT")
  "$AVBTOOL" add_hash_footer --image "$2" \
    --partition_name init_boot --partition_size "$ps" --salt "$salt"
}

echo "== 1. checker unit tests (synthetic fixtures) =="
python3 tests/test_check_bundle.py

echo "== 2. real kernel dist + real OHOS images (panther-images-08 content via pinned r2 snapshot) =="
[ -d "$KERNEL_DIST" ] || { echo "kernel dist missing: $KERNEL_DIST" >&2; exit 1; }
[ -d "$OHOS_DIR" ] || { echo "OHOS images dir missing: $OHOS_DIR" >&2; exit 1; }
[ -f "$OHOS_SHA_LIST" ] || { echo "OHOS sha256 list missing: $OHOS_SHA_LIST" >&2; exit 1; }
ID="pack-real-$$"
bash scripts/pack-images.sh --build-id "$ID" --layout "$LAYOUT" \
  --ohos-dir "$OHOS_DIR" --ohos-sha256 "$OHOS_SHA_LIST" \
  --out-root "$WORK/out"
B="$WORK/out/$ID/bundle"
python3 scripts/check-bundle.py --bundle "$B/bundle.json" >"$WORK/real-check.log" \
  && ok "real pack -> check returns 0" || bad "real pack -> check"
# Repack review M2: the checker must echo the release gating status.
grep -q "release_status: final" "$WORK/real-check.log" \
  && ok "M2: checker echoes release_status final for the real bundle" \
  || bad "M2 final echo missing"
python3 - "$B/bundle.json" <<'PY' && ok "non-provisional pack records release_status=final (no note)" || bad "final release_status in manifest"
import json, sys
b = json.load(open(sys.argv[1]))
assert b["release_status"] == "final", b.get("release_status")
assert "release_note" not in b
PY
python3 - "$B/bundle.json" "$OHOS_DIR" "$OHOS_SHA_LIST" <<'PY' && ok "manifest records real sizes/hashes of panther-images-08" || bad "real sizes/hashes in manifest"
import json, sys
from pathlib import Path
b = json.loads(Path(sys.argv[1]).read_text())
ohos_dir, sha_list = Path(sys.argv[2]), Path(sys.argv[3])
assert b["ohos_build_id"] == "panther-images-08", b["ohos_build_id"]
assert b["ohos_source"]["build_id"] == "panther-images-08"
published = dict(reversed(line.split()) for line in sha_list.read_text().splitlines())
for name in ("system.img", "vendor.img", "userdata.img"):
    e = next(x for x in b["images"] if x["file"] == name)
    assert e["origin"] == "ohos" and e["ohos_build_id"] == "panther-images-08"
    assert e["size_bytes"] == (ohos_dir / name).stat().st_size, name
    assert e["sha256"] == published[name] == b["ohos_source"]["artifact_sha256"][name], name
    assert e["content_binding"] == "locked-source-hash", name
ib = next(x for x in b["images"] if x["file"] == "init_boot.img")
assert ib["derived_from"] == "ramdisk.img" and ib["origin"] == "ohos"
assert b["ohos_source"]["artifact_sha256"]["ramdisk.img"] == published["ramdisk.img"]
assert ib["size_bytes"] > (ohos_dir / "ramdisk.img").stat().st_size  # header added
# Review I2: assembly triplet binds locked ramdisk hash + params + product.
assert ib["assembly"]["source_sha256"] == published["ramdisk.img"]
assert ib["assembly"]["product_sha256"] == ib["sha256"]
assert ib["assembly"]["tool"] == "mkbootimg" and ib["assembly"]["header_version"] == 4
assert ib["content_binding"] == "assembly-triplet"
# Lane B E13: assembled init_boot must carry the stock-parameter AVB footer.
assert ib["assembly"]["avb"]["partition_size"] == 8388608
assert ib["assembly"]["avb"]["salt"] == "4e571a127164d00e6392f77dce400bfcc0d9a9af2a752c57f4bdb32b64ef7ecb"
assert ib["size_bytes"] == 8388608
assert b["super_capacity_bytes"] == 8531214336
PY

echo "== 2b. locked-tool re-verification (unpack_bootimg / avbtool) =="
U="$WORK/unpack"; mkdir -p "$U"
info() { python3 "$MKBOOTIMG_DIR/unpack_bootimg.py" --boot_img "$1" --out "$U" --format info; }
info "$B/boot.img" > "$U/boot.txt"
grep -q "boot image header version: 4" "$U/boot.txt" && grep -q "ramdisk size: 0" "$U/boot.txt" \
  && ok "boot.img header v4 without ramdisk" || bad "boot.img header facts"
info "$B/init_boot.img" > "$U/init_boot.txt"
grep -q "boot image header version: 4" "$U/init_boot.txt" \
  && ok "init_boot.img assembled header v4 (OHOS ramdisk)" || bad "init_boot.img header"
info "$B/vendor_kernel_boot.img" > "$U/vkb.txt"
grep -q "vendor boot image header version: 4" "$U/vkb.txt" \
  && grep -Eq "dtb size: [1-9]" "$U/vkb.txt" \
  && ok "vendor_kernel_boot header v4 with modules ramdisk + DTB" || bad "vendor_kernel_boot facts"
"$AVBTOOL" info_image --image "$B/boot.img" > "$U/avb.txt" 2>&1 \
  && grep -q "Footer version" "$U/avb.txt" \
  && ok "avbtool confirms boot.img AVB footer" || bad "avbtool boot.img"
# Lane B E13 regression: assembled init_boot must contain an AVBf footer and
# pass avbtool verify_image (bootloader rejects footer-less boot images).
python3 - "$B/init_boot.img" <<'PY' && ok "E13: init_boot has AVBf footer, padded to stock partition size" || bad "E13 init_boot AVB footer"
import sys
d = open(sys.argv[1], "rb").read()
assert len(d) == 8388608, len(d)
assert d[-64:-60] == b"AVBf", d[-64:-60]
PY
"$AVBTOOL" verify_image --image "$B/init_boot.img" > "$U/avb-init.txt" 2>&1 \
  && grep -q "Successfully verified sha256 hash" "$U/avb-init.txt" \
  && ok "E13: avbtool verify_image passes for assembled init_boot" || bad "E13 avbtool verify init_boot"
# Review N4 (R2B probe, now a permanent regression): a FRESH re-assembly
# from the locked ramdisk with the locked tools must be byte-identical to
# the packed artifact — continuous verification on the real artifacts.
assemble_init_boot "$OHOS_DIR/ramdisk.img" "$U/init_boot.re.img"
cmp "$U/init_boot.re.img" "$B/init_boot.img" \
  && ok "N4: fresh locked-tool re-assembly byte-identical to packed init_boot" \
  || bad "N4 re-assembly differs from packed init_boot"

echo "== 3. lightweight fake dist + fake OHOS: release flow and bad inputs =="
FAKE="$WORK/fake-dist"; mkdir -p "$FAKE"
for f in boot.img initramfs.img vendor_kernel_boot.img dtbo.img system_dlkm.img vendor_dlkm.img; do
  { printf 'FAKE-%s\n' "$f"; head -c 1024 /dev/zero; } > "$FAKE/$f"
done
for m in modules.load vendor_kernel_boot.modules.load system_dlkm.modules.load \
         vendor_dlkm.modules.load system_dlkm.modules.blocklist vendor_dlkm.modules.blocklist \
         init.insmod.panther.cfg; do
  cp "$KERNEL_DIST/$m" "$FAKE/$m"
done
(cd "$FAKE" && sha256sum boot.img initramfs.img vendor_kernel_boot.img dtbo.img \
   system_dlkm.img vendor_dlkm.img > boot-artifacts.sha256)
FOHOS="$WORK/ohos"; mkdir -p "$FOHOS"
for img in system vendor userdata ramdisk; do
  { printf 'FAKE-OHOS-%s (test fixture, not flashable)\n' "$img"; head -c 1024 /dev/zero; } \
    > "$FOHOS/$img.img"
done
# Review I4: OHOS layouts require a published sha256 list; the fake build
# gets its own list computed from the fake artifacts.
FAKE_SHA_LIST="$WORK/fake-ohos.sha256"
(cd "$FOHOS" && sha256sum system.img vendor.img userdata.img ramdisk.img > "$FAKE_SHA_LIST")
ID2="pack-fake-$$"
# I4 negative: without --ohos-sha256 the pack must refuse OHOS layouts.
if bash scripts/pack-images.sh --build-id "$ID2" --layout "$LAYOUT" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --out-root "$WORK/out" \
     >"$WORK/nosha.log" 2>&1; then
  bad "OHOS layout accepted without --ohos-sha256"
else
  grep -q -- "--ohos-sha256" "$WORK/nosha.log" \
    && ok "I4: OHOS layout without --ohos-sha256 refused" || bad "I4 wrong refusal reason"
fi
bash scripts/pack-images.sh --build-id "$ID2" --layout "$LAYOUT" \
  --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
  --provisional "test fixture release: gated on an external review, not flashable" \
  --out-root "$WORK/out" --release >/dev/null
FB="$WORK/out/$ID2/bundle"
cp "$FB/bundle.json" "$WORK/bundle.json.bak"

echo "== 3b. release archive =="
A="$WORK/out/$ID2/panther-$ID2.tar.gz"
tar -tzf "$A" > "$WORK/archive-list.txt"
grep -q "^bundle/bundle.json$" "$WORK/archive-list.txt" && ok "archive holds bundle/bundle.json" || bad "archive manifest"
grep -q "^scripts/check-bundle.py$" "$WORK/archive-list.txt" && grep -q "^scripts/collect-boot.sh$" "$WORK/archive-list.txt" \
  && ok "archive holds same-commit checker + collect-boot" || bad "archive scripts"
SHA="$A.sha256"
[ "$(wc -l < "$SHA")" -eq 1 ] && ! grep -q "/" "$SHA" \
  && ok ".sha256 holds one relative filename" || bad ".sha256 format"
(cd "$WORK/out/$ID2" && sha256sum -c "panther-$ID2.tar.gz.sha256" >/dev/null) \
  && ok "archive sha256 self-check" || bad "archive sha256"
grep -q "$(git rev-parse HEAD)" "$FB/bundle.json" \
  && ok "manifest records the port commit" || bad "port commit in manifest"
# M4: archived scripts must be byte-identical to git HEAD.
mkdir -p "$WORK/head-scripts" "$WORK/arch-extract"
git show HEAD:scripts/check-bundle.py > "$WORK/head-scripts/check-bundle.py"
git show HEAD:scripts/collect-boot.sh > "$WORK/head-scripts/collect-boot.sh"
tar -xzf "$A" -C "$WORK/arch-extract" scripts
cmp "$WORK/arch-extract/scripts/check-bundle.py" "$WORK/head-scripts/check-bundle.py" \
  && cmp "$WORK/arch-extract/scripts/collect-boot.sh" "$WORK/head-scripts/collect-boot.sh" \
  && ok "M4: archive scripts byte-identical to git HEAD" || bad "M4 archive/HEAD skew"
# --provisional: release-level gating recorded INSIDE the archive manifest
# and as a PROVISIONAL marker beside the archive; checker accepts it.
python3 - "$FB/bundle.json" <<'PY' && ok "provisional release recorded in manifest (release_status + note)" || bad "provisional manifest fields"
import json, sys
b = json.load(open(sys.argv[1]))
assert b["release_status"] == "provisional", b.get("release_status")
assert b["release_note"], "missing release_note"
PY
[ -f "$WORK/out/$ID2/PROVISIONAL" ] && grep -q "$ID2" "$WORK/out/$ID2/PROVISIONAL" \
  && ok "PROVISIONAL marker lands beside the archive" || bad "PROVISIONAL marker"
python3 scripts/check-bundle.py --bundle "$FB/bundle.json" >"$WORK/prov-check.log" \
  && ok "provisional bundle passes check" || bad "provisional bundle check"
# Repack review M2: provisional status AND note must be echoed to consumers.
grep -q "release_status: provisional" "$WORK/prov-check.log" \
  && grep -q "release_note: test fixture release" "$WORK/prov-check.log" \
  && ok "M2: checker echoes provisional status + note" || bad "M2 provisional echo missing"

echo "== 3c. truncated archive rejected BEFORE unpack (sha256 first) =="
mkdir -p "$WORK/trunc"
head -c $(( $(stat -c %s "$A") / 2 )) "$A" > "$WORK/trunc/panther-$ID2.tar.gz"
cp "$SHA" "$WORK/trunc/"
if (cd "$WORK/trunc" && sha256sum -c "panther-$ID2.tar.gz.sha256" >/dev/null 2>&1 \
      && tar -xzf "panther-$ID2.tar.gz"); then
  bad "truncated archive was accepted"
else
  [ ! -d "$WORK/trunc/bundle" ] \
    && ok "truncated archive fails sha256 step, never unpacked" || bad "partial unpack happened"
fi

echo "== 3d. released build id is frozen =="
if bash scripts/pack-images.sh --build-id "$ID2" --layout "$LAYOUT" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
     --out-root "$WORK/out" >/dev/null 2>&1; then
  bad "released id was reused"
else
  ok "released id refused, rebuild needs a new id"
fi

echo "== 3e. incremental rebuild: new pack id + new OHOS build id =="
ID3="pack-fix-$$"
bash scripts/pack-images.sh --build-id "$ID3" --layout "$LAYOUT" \
  --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
  --ohos-build-id panther-images-09-fix \
  --out-root "$WORK/out" >/dev/null
python3 - "$WORK/out/$ID3/bundle/bundle.json" <<'PY' && ok "rebuild with new OHOS build id (no hardcoded images-08)" || bad "rebuild override"
import json, sys
b = json.load(open(sys.argv[1]))
assert b["ohos_build_id"] == "panther-images-09-fix"
assert b["ohos_source"]["build_id"] == "panther-images-09-fix"
assert all(e["ohos_build_id"] == "panther-images-09-fix"
           for e in b["images"] if e["origin"] == "ohos")
PY
python3 scripts/check-bundle.py --bundle "$WORK/out/$ID3/bundle/bundle.json" >/dev/null \
  && ok "rebuilt bundle passes check" || bad "rebuilt bundle check"

echo "== 3f. I4: kernel anchor outside dist lock needs --allow-unlocked =="
FAKE2="$WORK/fake-dist-nolock"; cp -r "$FAKE" "$FAKE2"
grep -v " vendor_dlkm.img$" "$FAKE2/boot-artifacts.sha256" > "$FAKE2/rec.tmp"
mv "$FAKE2/rec.tmp" "$FAKE2/boot-artifacts.sha256"
if bash scripts/pack-images.sh --build-id "kprobe-$$" --layout "$LAYOUT" \
     --kernel-dist "$FAKE2" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
     --out-root "$WORK/out" >"$WORK/kprobe.log" 2>&1; then
  bad "unlocked kernel anchor accepted without --allow-unlocked"
else
  grep -q -- "--allow-unlocked" "$WORK/kprobe.log" \
    && ok "I4: unlocked kernel anchor refused without --allow-unlocked" || bad "I4 wrong refusal reason"
fi
bash scripts/pack-images.sh --build-id "kprobe2-$$" --layout "$LAYOUT" \
  --kernel-dist "$FAKE2" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
  --allow-unlocked --out-root "$WORK/out" >"$WORK/kprobe2.log" 2>&1
grep -q "WARNING" "$WORK/kprobe2.log" \
  && ok "I4: --allow-unlocked prints loud warning" || bad "I4 no warning"
python3 - "$WORK/out/kprobe2-$$/bundle/bundle.json" <<'PY' && ok "I4: unlocked anchor recorded in manifest" || bad "I4 unlocked_anchors missing"
import json, sys
b = json.load(open(sys.argv[1]))
assert b["kernel_source"]["unlocked_anchors"] == ["vendor_dlkm.img"]
PY
python3 scripts/check-bundle.py --bundle "$WORK/out/kprobe2-$$/bundle/bundle.json" >/dev/null \
  && ok "I4: allow-unlocked bundle passes check" || bad "I4 allow-unlocked check"

echo "== 3g. M4: release refuses dirty scripts/ worktree =="
cp scripts/check-bundle.py "$WORK/check-bundle.py.orig"
printf '\n# dirty-worktree probe\n' >> scripts/check-bundle.py
if bash scripts/pack-images.sh --build-id "dirty-$$" --layout "$LAYOUT" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
     --out-root "$WORK/out" --release >"$WORK/dirty.log" 2>&1; then
  bad "release accepted dirty scripts/"
else
  grep -q "uncommitted" "$WORK/dirty.log" \
    && ok "M4: release refuses dirty scripts/ worktree" || bad "M4 wrong refusal reason"
fi
cp "$WORK/check-bundle.py.orig" scripts/check-bundle.py
rm "$WORK/check-bundle.py.orig"

echo "== 3h. M1: unsafe layout filenames refused before staging =="
python3 - "$LAYOUT" "$WORK/evil-layout.json" <<'PY'
import json, sys
layout = json.load(open(sys.argv[1]))
layout["images"][0]["file"] = "../../escape.img"
json.dump(layout, open(sys.argv[2], "w"))
PY
if bash scripts/pack-images.sh --build-id "evil-$$" --layout "$WORK/evil-layout.json" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
     --out-root "$WORK/out" >"$WORK/evil.log" 2>&1; then
  bad "unsafe layout filename accepted"
else
  grep -q "layout schema invalid" "$WORK/evil.log" \
    && ok "M1: unsafe filename refused at layout precheck" || bad "M1 wrong refusal reason"
fi
[ ! -e "$WORK/out/evil-$$" ] && ok "M1: no staging/output leftovers" || bad "M1 leftovers"

echo "== 3i. N1: partial OHOS sha256 list must be refused =="
# Review P5b construction: drop the userdata line from the published list;
# every consumed OHOS anchor must be covered (symmetric with kernel side).
grep -v " userdata.img$" "$FAKE_SHA_LIST" > "$WORK/partial-ohos.sha256"
if bash scripts/pack-images.sh --build-id "partial-$$" --layout "$LAYOUT" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$WORK/partial-ohos.sha256" \
     --out-root "$WORK/out" >"$WORK/partial.log" 2>&1; then
  bad "partial OHOS sha256 list accepted"
else
  grep -q "does not cover" "$WORK/partial.log" \
    && ok "N1: partial OHOS list refused (userdata anchor uncovered)" || bad "N1 wrong refusal reason"
fi
[ ! -e "$WORK/out/partial-$$" ] && ok "N1: no staging/output leftovers" || bad "N1 leftovers"

echo "== 4. five bad-input classes (all must exit non-zero) =="
mutate() { python3 - "$FB/bundle.json" "$1" <<'PY'
import json, sys
path, case = sys.argv[1], sys.argv[2]
b = json.load(open(path))
if case == "device":
    b["product"] = "cheetah"
elif case == "slot":
    b["images"][0]["slot"] = "b"
elif case == "oversize":
    b["images"][0]["max_bytes"] = 1024
elif case == "super-oversize":
    next(e for e in b["images"] if e["file"] == "system.img")["max_bytes"] = 9000000000
elif case == "super-missing":
    del b["super_capacity_bytes"]
elif case == "synthetic-origin":
    next(e for e in b["images"] if e["file"] == "system.img")["origin"] = "ohos-synthetic"
elif case == "derived-no-triplet":
    next(e for e in b["images"] if e["file"] == "init_boot.img").pop("assembly")
elif case == "derived-src-hash":
    next(e for e in b["images"] if e["file"] == "init_boot.img")["assembly"]["source_sha256"] = "0" * 64
elif case == "mixed-id":
    next(e for e in b["images"] if e["file"] == "vendor_dlkm.img")["kernel_build_id"] = "pantah-stock-02"
elif case == "mixed-meta":
    b["metadata_files"][0]["kernel_build_id"] = "pantah-stock-02"
json.dump(b, open(path, "w"))
PY
}
restore() { cp "$WORK/bundle.json.bak" "$FB/bundle.json"; }
expect_fail() { # label, stderr fragment
  local out rc=0
  out="$(python3 scripts/check-bundle.py --bundle "$FB/bundle.json" 2>&1)" || rc=$?
  if [ "$rc" -ne 0 ] && grep -q "$2" <<<"$out"; then
    ok "$1 (exit $rc: $(head -1 <<<"$out"))"
  else
    bad "$1 (rc=$rc out=$out)"
  fi
}

mutate device;    expect_fail "bad-input 1 wrong device codename" "product";        restore
mutate slot;      expect_fail "bad-input 2 wrong slot mapping" "slot";             restore
mutate oversize;  expect_fail "bad-input 3 image exceeds capacity" "capacity";     restore
mutate super-oversize; expect_fail "bad-input 3b super group exceeds super capacity" "super capacity"; restore
mutate super-missing; expect_fail "I3 super_capacity_bytes is mandatory" "super_capacity_bytes"; restore
mutate synthetic-origin; expect_fail "I1 ohos-synthetic origin rejected" "origin"; restore
mutate derived-no-triplet; expect_fail "I2 derived image needs assembly triplet" "assembly triplet"; restore
mutate derived-src-hash; expect_fail "I2 assembly source hash must match locked ramdisk" "assembly source hash"; restore
# 4: tamper one byte, keep size; manifest hash no longer matches.
python3 - "$FB/boot.img" <<'PY'
import sys
p = sys.argv[1]
data = bytearray(open(p, "rb").read()); data[100] ^= 0xFF
open(p, "wb").write(data)
PY
expect_fail "bad-input 4 tampered file" "SHA-256"
python3 - "$FB/boot.img" <<'PY'
import sys
p = sys.argv[1]
data = bytearray(open(p, "rb").read()); data[100] ^= 0xFF
open(p, "wb").write(data)
PY
mutate mixed-id;  expect_fail "bad-input 5a mixed kernel build id" "kernel build"; restore
mutate mixed-meta; expect_fail "bad-input 5b mixed metadata group" "metadata kernel build"; restore
# 5c: swap in a same-size kernel image from a different build with a
# self-consistent manifest; the locked source hash must still reject it.
python3 - "$FB" <<'PY'
import hashlib, json, sys
from pathlib import Path
fb = Path(sys.argv[1])
img = fb / "vendor_dlkm.img"
data = bytearray(img.read_bytes()); data[50] ^= 0xAA
img.write_bytes(data)
b = json.loads((fb / "bundle.json").read_text())
e = next(x for x in b["images"] if x["file"] == "vendor_dlkm.img")
e["sha256"] = hashlib.sha256(data).hexdigest()
(fb / "bundle.json").write_text(json.dumps(b))
PY
expect_fail "bad-input 5c foreign kernel image vs locked source hash" "locked kernel source hash"
restore
cp "$FAKE/vendor_dlkm.img" "$FB/vendor_dlkm.img"
# 5d: same trick on a real-origin OHOS image: self-consistent manifest but
# foreign content vs the locked OHOS source hash.
python3 - "$FB" <<'PY'
import hashlib, json, sys
from pathlib import Path
fb = Path(sys.argv[1])
img = fb / "system.img"
data = bytearray(img.read_bytes()); data[50] ^= 0xAA
img.write_bytes(data)
b = json.loads((fb / "bundle.json").read_text())
e = next(x for x in b["images"] if x["file"] == "system.img")
e["sha256"] = hashlib.sha256(data).hexdigest()
(fb / "bundle.json").write_text(json.dumps(b))
PY
expect_fail "bad-input 5d foreign OHOS image vs locked source hash" "locked OHOS source hash"
restore
cp "$FOHOS/system.img" "$FB/system.img"
# I2 probe: tamper the DERIVED init_boot product AND update the manifest
# sha256/size so it is self-consistent; the stale assembly product hash
# must still reject it.
python3 - "$FB" <<'PY'
import hashlib, json, sys
from pathlib import Path
fb = Path(sys.argv[1])
img = fb / "init_boot.img"
data = bytearray(img.read_bytes()); data[0] ^= 0xFF
img.write_bytes(data)
b = json.loads((fb / "bundle.json").read_text())
e = next(x for x in b["images"] if x["file"] == "init_boot.img")
e["sha256"] = hashlib.sha256(data).hexdigest()
e["size_bytes"] = len(data)
(fb / "bundle.json").write_text(json.dumps(b))
PY
expect_fail "I2 derived product tamper (self-consistent manifest) rejected" "assembly product hash"
restore
# Re-assemble init_boot exactly as pack does (deterministic, byte-identical):
# mkbootimg v4 + stock AVB footer. Also repairs the image after the I2 probe.
reassemble_init_boot() { assemble_init_boot "$FOHOS/ramdisk.img" "$FB/init_boot.img"; }
reassemble_init_boot
# E13 regression: corrupting the AVB footer magic must be rejected offline.
python3 - "$FB/init_boot.img" <<'PY'
import sys
p = sys.argv[1]
d = bytearray(open(p, "rb").read()); d[-64] ^= 0xFF
open(p, "wb").write(d)
PY
expect_fail "E13 footer-less/corrupt assembled init_boot rejected" "AVB hash footer"
reassemble_init_boot
# N2 regression: the declared avb.partition_size must equal the product
# size (add_hash_footer pads to the stock partition size); a self-consistent
# manifest with a wrong partition_size must still be rejected.
python3 - "$FB/bundle.json" <<'PY'
import json, sys
p = sys.argv[1]
b = json.load(open(p))
e = next(x for x in b["images"] if x["file"] == "init_boot.img")
e["assembly"]["avb"]["partition_size"] += 4096
json.dump(b, open(p, "w"))
PY
expect_fail "N2 size != avb.partition_size rejected" "avb.partition_size"
restore
python3 scripts/check-bundle.py --bundle "$FB/bundle.json" >/dev/null \
  && ok "compliant bundle still returns 0 after restore" || bad "compliant restore"

echo "== 5. failed pack keeps previous passing bundle (UNRELEASED id) =="
# Review I5: exercise the real failure path, not the released-id freeze.
# First a normal passing pack of an unreleased id establishes the old bundle.
ID4="pack-keep-$$"
bash scripts/pack-images.sh --build-id "$ID4" --layout "$LAYOUT" \
  --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
  --out-root "$WORK/out" >/dev/null
KB="$WORK/out/$ID4/bundle"
BEFORE="$(sha256sum "$KB/bundle.json" | cut -d' ' -f1)"
rm "$FOHOS/system.img"
if bash scripts/pack-images.sh --build-id "$ID4" --layout "$LAYOUT" \
     --kernel-dist "$FAKE" --ohos-dir "$FOHOS" --ohos-sha256 "$FAKE_SHA_LIST" \
     --out-root "$WORK/out" >"$WORK/keep.log" 2>&1; then
  bad "pack succeeded with a missing OHOS artifact"
else
  AFTER="$(sha256sum "$KB/bundle.json" | cut -d' ' -f1)"
  [ "$BEFORE" = "$AFTER" ] && [ -z "$(find "$WORK/out/$ID4" -name '.staging.*')" ] \
    && ok "I5: failed pack kept previous bundle, no staging leftovers" || bad "I5 previous bundle not preserved"
fi
{ printf 'FAKE-OHOS-system (test fixture, not flashable)\n'; head -c 1024 /dev/zero; } \
  > "$FOHOS/system.img"

echo
echo "test_pack_bundle: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
