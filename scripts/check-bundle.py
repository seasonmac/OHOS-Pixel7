#!/usr/bin/env python3
"""Validate offline integrity and the planned Pixel 7 partition mapping.

Offline-only: no device access, no network, no build.  Exit 0 iff the bundle
is compliant; any violation exits 1 with a diagnostic on stderr.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


SLOTTED_PARTITIONS = {
    "boot", "init_boot", "vendor_boot", "vendor_kernel_boot", "dtbo",
    "vbmeta", "vbmeta_system", "vbmeta_vendor", "system", "system_ext",
    "vendor", "product", "odm", "system_dlkm", "vendor_dlkm", "odm_dlkm",
}
UNSLOTTED_PARTITIONS = {"super", "userdata", "metadata"}
# Boot-class partitions: the Pixel bootloader enforces AVB on these even for
# `fastboot boot` (Lane B device evidence, task-2probe-report root cause A).
BOOT_CLASS_PARTITIONS = {"boot", "init_boot", "vendor_kernel_boot"}
KERNEL_PARTITIONS = {
    "boot", "vendor_kernel_boot", "dtbo", "system_dlkm", "vendor_dlkm",
    "odm_dlkm",
}
SUPER_LOGICAL_PARTITIONS = {
    "system", "system_ext", "vendor", "product", "odm",
    "system_dlkm", "vendor_dlkm", "odm_dlkm",
}
ORIGINS = {"kernel", "ohos", "generated"}
MAPPING_STATUSES = {"final", "provisional"}
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
SPARSE_HEADER = struct.Struct("<I4H4I")


def expanded_size(handle, size):
    header = handle.read(SPARSE_HEADER.size)
    handle.seek(0)
    if not header.startswith(b"\x3a\xff\x26\xed"):
        return size
    if len(header) != SPARSE_HEADER.size:
        raise ValueError("truncated sparse header")
    _, major, _, file_header, chunk_header, block_size, blocks, chunks, _ = (
        SPARSE_HEADER.unpack(header)
    )
    if (major != 1 or file_header < SPARSE_HEADER.size or chunk_header < 12
            or file_header + chunk_header > size or block_size < 4
            or block_size % 4 or blocks == 0 or chunks == 0):
        raise ValueError("invalid sparse header")
    return block_size * blocks


def require_string(value, label):
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a non-empty string")
    return value


def check_kernel_source(bundle):
    source = bundle["kernel_source"]
    require_string(source["manifest_branch"], "kernel_source.manifest_branch")
    if not HEX40.fullmatch(source.get("common_revision", "")):
        raise ValueError("kernel_source.common_revision must be a 40-hex commit")
    require_string(source["version"], "kernel_source.version")
    locked = source["artifact_sha256"]
    if not isinstance(locked, dict) or not locked:
        raise ValueError("kernel_source.artifact_sha256 must be a non-empty map")
    for name, digest in locked.items():
        require_string(name, "locked artifact name")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            raise ValueError(f"locked artifact {name}: invalid SHA-256")
    return locked


def check_ohos_source(bundle):
    """Real OHOS images must carry a build id and a locked source hash map."""
    if not any(entry.get("origin") == "ohos" for entry in bundle["images"]):
        return None
    require_string(bundle.get("ohos_build_id"), "ohos_build_id")
    source = bundle["ohos_source"]
    if source.get("build_id") != bundle["ohos_build_id"]:
        raise ValueError("ohos_source.build_id does not match ohos_build_id")
    locked = source["artifact_sha256"]
    if not isinstance(locked, dict) or not locked:
        raise ValueError("ohos_source.artifact_sha256 must be a non-empty map")
    for name, digest in locked.items():
        require_string(name, "locked OHOS artifact name")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            raise ValueError(f"locked OHOS artifact {name}: invalid SHA-256")
    return locked


def check_slot_strategy(bundle):
    strategy = bundle["slot_strategy"]
    if strategy.get("type") != "A/B":
        raise ValueError("slot_strategy.type must be A/B for panther")
    if strategy.get("policy") != "active":
        raise ValueError("slot_strategy.policy must be 'active' (flash active slot)")
    active = strategy.get("active_slot")
    if active not in {"a", "b"}:
        raise ValueError(f"slot_strategy.active_slot invalid: {active!r}")
    return active


def check_assembly_triplet(name, entry, locked_map):
    """Derived images cannot be re-assembled offline (stdlib only). Bind them
    to the locked source via: locked source hash + assembly params + product
    hash. This rejects after-the-fact product/hash edits, but content
    equivalence with a fresh assembly must be verified on device."""
    assembly = entry.get("assembly")
    if not isinstance(assembly, dict):
        raise ValueError(f"{name}: derived image requires an assembly triplet")
    if assembly.get("source_sha256") != locked_map[entry["derived_from"]]:
        raise ValueError(
            f"{name}: assembly source hash does not match the locked source hash")
    if assembly.get("product_sha256") != entry["sha256"]:
        raise ValueError(
            f"{name}: assembly product hash does not match the manifest hash "
            "(tampered assembly?)")
    if assembly.get("tool") != "mkbootimg" or assembly.get("header_version") != 4:
        raise ValueError(f"{name}: unsupported assembly parameters")
    if entry["partition"] in BOOT_CLASS_PARTITIONS:
        avb = assembly.get("avb")
        if (not isinstance(avb, dict)
                or type(avb.get("partition_size")) is not int
                or avb["partition_size"] <= 0):
            raise ValueError(
                f"{name}: boot-class assembly requires avb.partition_size "
                "(bootloader rejects footer-less boot images)")


def check_image(directory, entry, bundle, active_slot, locked, ohos_locked):
    name = entry["file"]
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise ValueError(f"invalid image filename: {name!r}")
    image = directory / name
    if image.is_symlink() or not image.is_file():
        raise ValueError(f"{name}: image is missing or not a regular file")

    partition, slot = entry["partition"], entry["slot"]
    if partition in SLOTTED_PARTITIONS:
        if slot != active_slot:
            raise ValueError(
                f"{name}: invalid slot for {partition}: {slot!r} "
                f"(active slot is {active_slot!r}; policy refuses non-active slots)")
    elif partition not in UNSLOTTED_PARTITIONS or slot != "none":
        raise ValueError(f"{name}: unknown partition or invalid slot: {partition}/{slot}")

    origin = entry.get("origin")
    if origin not in ORIGINS:
        raise ValueError(f"{name}: unknown origin: {origin!r}")
    if partition in KERNEL_PARTITIONS and origin != "kernel":
        raise ValueError(f"{name}: kernel partition {partition} must use the kernel group")

    kernel_build_id = bundle["kernel_build_id"]
    # T4: generated images (vbmeta) have no kernel/ohos source binding;
    # their integrity is verified by size + sha256 + generation params below.
    if origin == "generated":
        gen = entry.get("generation")
        if not isinstance(gen, dict) or gen.get("tool") != "avbtool":
            raise ValueError(f"{name}: generated image requires generation.tool=avbtool")
        if type(gen.get("flags")) is not int:
            raise ValueError(f"{name}: generation.flags must be an integer")
    elif origin == "kernel":
        if entry.get("kernel_build_id") != kernel_build_id:
            raise ValueError(f"{name}: kernel build does not match the bundle")
        source_file = entry.get("source_file")
        derived_from = entry.get("derived_from")
        anchor = derived_from if derived_from else source_file
        if not anchor or anchor not in locked:
            raise ValueError(
                f"{name}: kernel source {anchor!r} is not in the locked artifact set "
                "(mixed module group?)")
        if derived_from and source_file:
            raise ValueError(f"{name}: cannot set both source_file and derived_from")
        if derived_from:
            check_assembly_triplet(name, entry, locked)
    elif origin == "ohos":
        if entry.get("ohos_build_id") != bundle["ohos_build_id"]:
            raise ValueError(f"{name}: OHOS build does not match the bundle")
        source_file = entry.get("source_file")
        derived_from = entry.get("derived_from")
        anchor = derived_from if derived_from else source_file
        if not anchor or anchor not in ohos_locked:
            raise ValueError(
                f"{name}: OHOS source {anchor!r} is not in the locked artifact set "
                "(mixed OHOS build?)")
        if derived_from and source_file:
            raise ValueError(f"{name}: cannot set both source_file and derived_from")
        if derived_from:
            check_assembly_triplet(name, entry, ohos_locked)

    status = entry.get("mapping_status")
    if status not in MAPPING_STATUSES:
        raise ValueError(f"{name}: invalid mapping_status: {status!r}")
    if status == "provisional":
        require_string(entry.get("pending_reason"), f"{name}: pending_reason")

    size = image.stat().st_size
    if size == 0 or type(entry["size_bytes"]) is not int or entry["size_bytes"] != size:
        raise ValueError(f"{name}: size does not match the manifest")
    capacity = entry["max_bytes"]
    if type(capacity) is not int or capacity <= 0:
        raise ValueError(f"{name}: invalid partition capacity")
    with image.open("rb") as handle:
        if entry.get("derived_from"):
            if handle.read(8) != b"ANDROID!":
                raise ValueError(f"{name}: assembled boot image lacks ANDROID! magic")
            if partition in BOOT_CLASS_PARTITIONS:
                # Lane B E13: mkbootimg strips the AVB hash footer and the
                # bootloader refuses footer-less boot images; require AVBf.
                if size < 64:
                    raise ValueError(f"{name}: image too small for an AVB footer")
                handle.seek(-64, 2)
                footer = handle.read(64)
                if footer[:4] != b"AVBf":
                    raise ValueError(
                        f"{name}: assembled boot image lacks AVB hash footer (AVBf)")
                # Review N2: parse the embedded footer geometry (avbtool
                # AvbFooter, big-endian: magic, major, minor, original size,
                # vbmeta offset, vbmeta size, 28B padding). add_hash_footer
                # layout: original data + vbmeta + zero padding + footer at
                # the very end of the stock-sized partition.
                _, fmaj, _fmin, orig_size, vbmeta_off, vbmeta_size = (
                    struct.unpack(">4sIIQQQ", footer[:36]))
                # Review fix1 follow-up observation 1: only AvbFooter major
                # version 1 is understood; a foreign major must be rejected,
                # not silently parsed with the v1 layout.
                if fmaj != 1:
                    raise ValueError(
                        f"{name}: unsupported AVB footer major version {fmaj} "
                        "(expected 1)")
                if (orig_size + vbmeta_size + 64 > size
                        or vbmeta_off != orig_size
                        or vbmeta_off + vbmeta_size > size - 64):
                    raise ValueError(
                        f"{name}: AVB footer geometry inconsistent "
                        f"(original_image_size={orig_size}, vbmeta_offset={vbmeta_off}, "
                        f"vbmeta_size={vbmeta_size}, image size={size})")
                avb = entry.get("assembly", {}).get("avb", {})
                partition_size = avb.get("partition_size")
                if type(partition_size) is int and size != partition_size:
                    raise ValueError(
                        f"{name}: image size {size} != avb.partition_size "
                        f"{partition_size} (footer must pad to the stock partition size)")
        handle.seek(0)
        if expanded_size(handle, size) > capacity:
            raise ValueError(f"{name}: image exceeds partition capacity")
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != entry["sha256"]:
        raise ValueError(f"{name}: SHA-256 does not match the manifest")
    if origin == "kernel" and not entry.get("derived_from"):
        if digest != locked[entry["source_file"]]:
            raise ValueError(
                f"{name}: content does not match the locked kernel source hash "
                "(mixed module group or tampered artifact)")
    if origin == "ohos" and not entry.get("derived_from"):
        if digest != ohos_locked[entry["source_file"]]:
            raise ValueError(
                f"{name}: content does not match the locked OHOS source hash "
                "(mixed OHOS build or tampered artifact)")
    return partition, slot


def check_metadata(directory, bundle):
    entries = bundle["metadata_files"]
    if not isinstance(entries, list):
        raise ValueError("metadata_files must be a list")
    kernel_build_id = bundle["kernel_build_id"]
    for entry in entries:
        name = entry["file"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
            raise ValueError(f"invalid metadata filename: {name!r}")
        if entry.get("kernel_build_id") != kernel_build_id:
            raise ValueError(f"{name}: metadata kernel build does not match the bundle")
        path = directory / "metadata" / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{name}: metadata file is missing")
        size = path.stat().st_size
        if type(entry.get("size_bytes")) is not int or entry["size_bytes"] != size:
            raise ValueError(f"{name}: metadata size does not match the manifest")
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"{name}: metadata SHA-256 does not match the manifest")


def check_pending(bundle):
    pending = bundle["pending"]
    if not isinstance(pending, list):
        raise ValueError("pending must be a list (may be empty)")
    for item in pending:
        require_string(item.get("item"), "pending.item")
        require_string(item.get("reason"), "pending.reason")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    try:
        bundle = json.loads(args.bundle.read_text())
        if bundle["product"] != "panther":
            raise ValueError("bundle product must be panther")
        if not bundle["build_id"] or not bundle["kernel_build_id"]:
            raise ValueError("build and kernel build IDs are required")
        if not HEX40.fullmatch(bundle.get("port_commit", "")):
            raise ValueError("port_commit must record the 40-hex port repo commit")
        locked = check_kernel_source(bundle)
        active_slot = check_slot_strategy(bundle)
        images = bundle["images"]
        if not isinstance(images, list) or not images:
            raise ValueError("bundle must contain at least one image")
        ohos_locked = check_ohos_source(bundle)
        seen = set()
        provisional = 0
        for entry in images:
            mapping = check_image(args.bundle.parent, entry, bundle, active_slot,
                                  locked, ohos_locked)
            if mapping in seen:
                raise ValueError(f"duplicate partition mapping: {mapping}")
            seen.add(mapping)
            provisional += entry.get("mapping_status") == "provisional"
        # super capacity is MANDATORY for panther bundles: deleting the field
        # must not disable the group-capacity defense.
        super_capacity = bundle["super_capacity_bytes"]
        if type(super_capacity) is not int or super_capacity <= 0:
            raise ValueError("invalid super_capacity_bytes")
        logical_total = sum(entry["max_bytes"] for entry in images
                            if entry["partition"] in SUPER_LOGICAL_PARTITIONS)
        if logical_total > super_capacity:
            raise ValueError(
                f"super logical partition sizes ({logical_total}) exceed "
                f"super capacity ({super_capacity})")
        check_metadata(args.bundle.parent, bundle)
        check_pending(bundle)
        # Optional release-level provisional marking (pack --provisional):
        # the whole release is gated on an external review, distinct from
        # per-image mapping_status. If present it must be well-formed.
        release_status = bundle.get("release_status")
        if release_status is not None:
            if release_status not in {"provisional", "final"}:
                raise ValueError(f"invalid release_status: {release_status!r}")
            if release_status == "provisional":
                require_string(bundle.get("release_note"), "release_note")
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified panther bundle {bundle['build_id']} ({len(seen)} images, "
          f"{provisional} provisional, commit {bundle['port_commit'][:12]})")
    # Repack review M2: echo the release-level gating status so consumers
    # see it after unpack (the PROVISIONAL file / pack WARNING live beside
    # the archive and do not travel with a copied tar). Absent fields keep
    # the backward-compatible behavior above: accepted, nothing echoed.
    if release_status == "provisional":
        print(f"release_status: provisional; release_note: {bundle['release_note']}")
    elif release_status == "final":
        print("release_status: final")


if __name__ == "__main__":
    main()
