import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).resolve().parents[1] / "scripts/check-bundle.py"


def avb_hash_footer_image(payload, vbmeta, partition_size):
    """Synthetic boot-class image with a geometrically consistent AVB hash
    footer, mirroring avbtool add_hash_footer: original data + vbmeta +
    zero padding + 64-byte footer at the end of the stock-sized partition
    (review N2: the checker parses original_image_size/vbmeta_offset/
    vbmeta_size and enforces size_bytes == avb.partition_size)."""
    orig = len(payload)
    assert orig + len(vbmeta) + 64 <= partition_size
    footer = struct.pack(">4sIIQQQ28s", b"AVBf", 1, 0, orig, orig,
                         len(vbmeta), b"\x00" * 28)
    padding = b"\x00" * (partition_size - orig - len(vbmeta) - 64)
    return payload + vbmeta + padding + footer


class CheckBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = tempfile.TemporaryDirectory()
        self.addCleanup(self.fixture.cleanup)
        self.root = Path(self.fixture.name)
        self.image = self.root / "boot.img"
        self.image.write_bytes(b"boot-image")
        digest = hashlib.sha256(self.image.read_bytes()).hexdigest()
        self.data = {
            "product": "panther",
            "build_id": "first",
            "kernel_build_id": "kernel-first",
            "port_commit": "a" * 40,
            "kernel_source": {
                "manifest_branch": "android-gs-pantah-6.1-android16",
                "common_revision": "b" * 40,
                "version": "6.1.124",
                "artifact_sha256": {"boot.img": digest},
            },
            "slot_strategy": {"type": "A/B", "active_slot": "a", "policy": "active"},
            "super_capacity_bytes": 1 << 30,
            "images": [{
                "file": "boot.img",
                "partition": "boot",
                "slot": "a",
                "origin": "kernel",
                "source_file": "boot.img",
                "size_bytes": 10,
                "max_bytes": 64 * 1024 * 1024,
                "sha256": digest,
                "kernel_build_id": "kernel-first",
                "mapping_status": "final",
            }],
            "metadata_files": [],
            "pending": [],
        }
        self.entry = self.data["images"][0]

    def check(self):
        manifest = self.root / "bundle.json"
        manifest.write_text(json.dumps(self.data))
        return subprocess.run(
            [sys.executable, CHECKER, "--bundle", manifest],
            capture_output=True, text=True, check=False,
        )

    def assertFails(self, fragment):
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(fragment, result.stderr)

    def test_valid_image(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    # -- bad input class 1: wrong device codename -------------------------
    def test_wrong_product(self):
        self.data["product"] = "cheetah"
        self.assertFails("product")

    # -- bad input class 2: wrong slot mapping ----------------------------
    def test_wrong_slot(self):
        self.entry["slot"] = "none"
        self.assertFails("slot")

    def test_non_active_slot_refused(self):
        self.entry["slot"] = "b"
        self.assertFails("slot")

    def test_bad_slot_strategy(self):
        self.data["slot_strategy"]["active_slot"] = "c"
        self.assertFails("active_slot")

    # -- bad input class 3: image exceeds partition capacity --------------
    def test_raw_image_exceeds_capacity(self):
        self.entry["max_bytes"] = 4
        self.assertFails("capacity")

    def test_sparse_expanded_size_exceeds_partition(self):
        header = struct.pack("<I4H4I", 0xed26ff3a, 1, 0, 28, 12, 4096, 64, 1, 0)
        image = header + struct.pack("<2H2I", 0xcac3, 0, 64, 12)
        self.image.write_bytes(image)
        self.entry.update(size_bytes=len(image), max_bytes=65536,
                          sha256=hashlib.sha256(image).hexdigest())
        self.assertFails("capacity")

    # -- bad input class 4: tampered file ----------------------------------
    def test_hash_mismatch(self):
        self.image.write_bytes(b"other-data")
        self.assertFails("SHA-256")

    def test_size_mismatch(self):
        self.entry["size_bytes"] = 11
        self.assertFails("size")

    # -- bad input class 5: mixed kernel/module groups ---------------------
    def test_mismatched_kernel_source(self):
        self.entry["kernel_build_id"] = "kernel-other"
        self.assertFails("kernel build")

    def test_locked_source_hash_mismatch(self):
        # Self-consistent manifest, but content differs from the locked
        # source build hash: a module/image from another build.
        self.image.write_bytes(b"foreign-img")
        digest = hashlib.sha256(b"foreign-img").hexdigest()
        self.entry.update(size_bytes=11, sha256=digest)
        self.assertFails("locked kernel source hash")

    def test_source_file_not_in_locked_set(self):
        self.entry["source_file"] = "boot-other.img"
        self.assertFails("locked artifact set")

    def test_metadata_mixed_kernel_build(self):
        meta = self.root / "metadata"
        meta.mkdir()
        (meta / "modules.load").write_text("kernel/mm/zsmalloc.ko\n")
        self.data["metadata_files"] = [{
            "file": "modules.load",
            "kernel_build_id": "kernel-other",
            "size_bytes": 22,
            "sha256": hashlib.sha256(b"kernel/mm/zsmalloc.ko\n").hexdigest(),
        }]
        self.assertFails("metadata kernel build")

    def test_metadata_hash_mismatch(self):
        meta = self.root / "metadata"
        meta.mkdir()
        content = b"kernel/mm/zsmalloc.ko\n"
        (meta / "modules.load").write_bytes(content)
        self.data["metadata_files"] = [{
            "file": "modules.load",
            "kernel_build_id": "kernel-first",
            "size_bytes": len(content),
            "sha256": "0" * 64,
        }]
        self.assertFails("metadata SHA-256")

    # -- schema / mapping hygiene ------------------------------------------
    def test_missing_port_commit(self):
        del self.data["port_commit"]
        self.assertFails("port_commit")

    def test_provisional_requires_reason(self):
        self.entry["mapping_status"] = "provisional"
        self.assertFails("pending_reason")

    def test_provisional_with_reason_passes(self):
        self.entry["mapping_status"] = "provisional"
        self.entry["pending_reason"] = "real OHOS image size pending"
        self.data["pending"] = [{"item": "boot.img", "reason": "size pending"}]
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unknown_origin(self):
        self.entry["origin"] = "somewhere"
        self.assertFails("origin")

    def test_kernel_partition_needs_kernel_origin(self):
        self.add_ohos_image()  # valid OHOS identity so the partition check is reached
        self.entry["origin"] = "ohos"
        del self.entry["kernel_build_id"]
        del self.entry["source_file"]
        self.assertFails("kernel group")

    def test_synthetic_origin_rejected(self):
        # Review I1: ohos-synthetic was an unlocked origin; it is removed.
        entry = self.add_ohos_image()
        entry["origin"] = "ohos-synthetic"
        self.assertFails("origin")

    def test_duplicate_mapping(self):
        second = dict(self.entry, file="boot2.img")
        (self.root / "boot2.img").write_bytes(b"boot-image")
        self.data["images"].append(second)
        self.assertFails("duplicate")

    def test_unknown_partition(self):
        self.entry["partition"] = "modem"
        self.assertFails("unknown partition")

    def test_derived_image_requires_boot_magic(self):
        self.entry.pop("source_file")
        self.entry["derived_from"] = "initramfs.img"
        self.entry["file"] = "init_boot.img"
        self.entry["partition"] = "init_boot"
        raw = b"raw-ramdisk"
        (self.root / "init_boot.img").write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        self.entry.update(size_bytes=len(raw), sha256=digest)
        self.data["kernel_source"]["artifact_sha256"]["initramfs.img"] = digest
        self.entry["assembly"] = {"tool": "mkbootimg", "header_version": 4,
                                  "source_sha256": digest, "product_sha256": digest,
                                  "avb": {"partition_name": "init_boot",
                                          "partition_size": 8388608}}
        self.assertFails("ANDROID!")

    def test_derived_image_with_magic_passes(self):
        self.entry.pop("source_file")
        self.entry["derived_from"] = "initramfs.img"
        self.entry["file"] = "init_boot.img"
        self.entry["partition"] = "init_boot"
        raw = avb_hash_footer_image(b"ANDROID!" + b"assembled", b"\x00" * 32, 4096)
        (self.root / "init_boot.img").write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        source_digest = hashlib.sha256(b"source-ramdisk").hexdigest()
        self.entry.update(size_bytes=len(raw), sha256=digest)
        self.data["kernel_source"]["artifact_sha256"]["initramfs.img"] = source_digest
        self.entry["assembly"] = {"tool": "mkbootimg", "header_version": 4,
                                  "source_sha256": source_digest,
                                  "product_sha256": digest,
                                  "avb": {"partition_name": "init_boot",
                                          "partition_size": 4096}}
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_derived_boot_missing_avb_footer_rejected(self):
        # Lane B E13: the bootloader refuses footer-less boot-class images;
        # the offline checker must refuse them too.
        self.entry.pop("source_file")
        self.entry["derived_from"] = "initramfs.img"
        self.entry["file"] = "init_boot.img"
        self.entry["partition"] = "init_boot"
        raw = b"ANDROID!" + b"assembled-no-footer" + b"\x00" * 64
        (self.root / "init_boot.img").write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        self.entry.update(size_bytes=len(raw), sha256=digest)
        self.data["kernel_source"]["artifact_sha256"]["initramfs.img"] = digest
        self.entry["assembly"] = {"tool": "mkbootimg", "header_version": 4,
                                  "source_sha256": digest, "product_sha256": digest,
                                  "avb": {"partition_name": "init_boot",
                                          "partition_size": 8388608}}
        self.assertFails("AVB hash footer")

    # -- review I2: derived content must be bound to the locked source ------
    def make_derived_ohos_entry(self):
        ramdisk = b"ohos-ramdisk"
        product = avb_hash_footer_image(b"ANDROID!" + b"assembled-init-boot",
                                        b"\x00" * 32, 4096)
        (self.root / "init_boot.img").write_bytes(product)
        self.data["ohos_source"]["artifact_sha256"]["ramdisk.img"] = (
            hashlib.sha256(ramdisk).hexdigest())
        entry = {
            "file": "init_boot.img", "partition": "init_boot", "slot": "a",
            "origin": "ohos", "ohos_build_id": "ohos-first",
            "derived_from": "ramdisk.img",
            "size_bytes": len(product), "max_bytes": 4096,
            "sha256": hashlib.sha256(product).hexdigest(),
            "mapping_status": "provisional", "pending_reason": "AVB pending",
            "assembly": {"tool": "mkbootimg", "header_version": 4,
                         "source_sha256": hashlib.sha256(ramdisk).hexdigest(),
                         "product_sha256": hashlib.sha256(product).hexdigest(),
                         "avb": {"partition_name": "init_boot",
                                 "partition_size": 4096}},
        }
        self.data["images"].append(entry)
        self.data["pending"] = [{"item": "init_boot.img", "reason": "AVB pending"}]
        return entry

    def test_derived_ohos_triplet_valid(self):
        self.add_ohos_image()
        self.make_derived_ohos_entry()
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_derived_missing_triplet_rejected(self):
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        del entry["assembly"]
        self.assertFails("assembly triplet")

    def test_derived_product_tamper_self_consistent_rejected(self):
        # Review probe: flip product content AND update manifest sha256/size
        # so the manifest is self-consistent; the stale assembly product
        # hash must still reject it.
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        path = self.root / "init_boot.img"
        data = bytearray(path.read_bytes())
        data[0] ^= 0xFF
        path.write_bytes(data)
        entry.update(sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data))
        self.assertFails("assembly product hash")

    def test_derived_wrong_source_hash_rejected(self):
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        entry["assembly"]["source_sha256"] = "0" * 64
        self.assertFails("assembly source hash")

    # -- review N2: AVB footer geometry + stock partition size --------------
    def test_boot_class_size_must_equal_avb_partition_size(self):
        # add_hash_footer pads to the stock partition size; an assembled
        # boot-class image whose size differs from avb.partition_size must
        # be rejected even when every hash is self-consistent.
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        entry["assembly"]["avb"]["partition_size"] += 4096
        self.assertFails("avb.partition_size")

    def test_avb_footer_geometry_rejected(self):
        # Self-consistent manifest (product hash updated), but the footer's
        # original_image_size field is corrupted: the parsed geometry must
        # be rejected, not just the AVBf magic.
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        path = self.root / "init_boot.img"
        data = bytearray(path.read_bytes())
        # original_image_size sits at footer offset 12 (magic 4 + ver 8).
        struct.pack_into(">Q", data, len(data) - 64 + 12, len(data))
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        entry["sha256"] = digest
        entry["assembly"]["product_sha256"] = digest
        self.assertFails("AVB footer geometry")

    def test_avb_footer_major_version_rejected(self):
        # Review fix1 follow-up observation 1: only AvbFooter major==1 is
        # understood. Self-consistent manifest, but footer major bumped to
        # 2: must be rejected, not parsed with the v1 layout.
        self.add_ohos_image()
        entry = self.make_derived_ohos_entry()
        path = self.root / "init_boot.img"
        data = bytearray(path.read_bytes())
        # major_version sits at footer offset 4 (right after the magic).
        struct.pack_into(">I", data, len(data) - 64 + 4, 2)
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        entry["sha256"] = digest
        entry["assembly"]["product_sha256"] = digest
        self.assertFails("major version")

    # -- release-level provisional marking (pack --provisional) -------------
    def test_release_status_provisional_requires_note(self):
        self.data["release_status"] = "provisional"
        self.assertFails("release_note")

    def test_release_status_provisional_with_note_passes(self):
        self.data["release_status"] = "provisional"
        self.data["release_note"] = "gated on boot-fix review closure"
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_release_status_invalid_rejected(self):
        self.data["release_status"] = "maybe"
        self.assertFails("release_status")

    # -- repack review M2: checker echoes the release gating status ---------
    def test_release_status_final_echoed(self):
        self.data["release_status"] = "final"
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("release_status: final", result.stdout)

    def test_release_status_provisional_echoed_with_note(self):
        self.data["release_status"] = "provisional"
        self.data["release_note"] = "gated on boot-fix review closure"
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("release_status: provisional", result.stdout)
        self.assertIn("release_note: gated on boot-fix review closure",
                      result.stdout)

    def test_release_status_absent_still_passes_without_echo(self):
        # Backward compatibility: older bundles without the fields are
        # accepted (existing defense) and nothing is echoed.
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("release_status", result.stdout)

    # -- real OHOS images: build id + locked source hashes ------------------
    def add_ohos_image(self, name="system.img", partition="system"):
        content = b"ohos-system-image"
        (self.root / name).write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        entry = {
            "file": name, "partition": partition, "slot": "a",
            "origin": "ohos", "source_file": name,
            "size_bytes": len(content), "max_bytes": 4096,
            "sha256": digest, "ohos_build_id": "ohos-first",
            "mapping_status": "final",
        }
        self.data["images"].append(entry)
        self.data["ohos_build_id"] = "ohos-first"
        self.data["ohos_source"] = {"build_id": "ohos-first",
                                    "artifact_sha256": {name: digest}}
        return entry

    def test_ohos_image_valid(self):
        self.add_ohos_image()
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_ohos_missing_build_id(self):
        self.add_ohos_image()
        del self.data["ohos_build_id"]
        self.assertFails("ohos_build_id")

    def test_ohos_missing_source_map(self):
        self.add_ohos_image()
        del self.data["ohos_source"]
        self.assertFails("ohos_source")

    def test_ohos_entry_build_mismatch(self):
        entry = self.add_ohos_image()
        entry["ohos_build_id"] = "ohos-other"
        self.assertFails("OHOS build")

    def test_ohos_locked_hash_mismatch(self):
        # Self-consistent manifest, foreign content: mixed OHOS build.
        entry = self.add_ohos_image()
        foreign = b"foreign-ohos"
        (self.root / entry["file"]).write_bytes(foreign)
        entry.update(size_bytes=len(foreign),
                     sha256=hashlib.sha256(foreign).hexdigest())
        self.assertFails("locked OHOS source hash")

    def test_ohos_source_not_in_locked_set(self):
        entry = self.add_ohos_image()
        entry["source_file"] = "system-other.img"
        self.assertFails("OHOS source")

    # -- super group capacity ------------------------------------------------
    def test_missing_super_capacity_required(self):
        # Review I3: deleting the field must not disable the group defense.
        del self.data["super_capacity_bytes"]
        self.assertFails("super_capacity_bytes")

    def test_super_group_oversize(self):
        entry = self.add_ohos_image()
        entry["max_bytes"] = 8192
        self.data["super_capacity_bytes"] = 4096
        self.assertFails("super capacity")

    def test_super_group_within_capacity(self):
        self.add_ohos_image()
        self.data["super_capacity_bytes"] = 4096
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
