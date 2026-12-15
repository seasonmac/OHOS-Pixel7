#!/usr/bin/env python3
"""Import only hash-pinned modules from local boot images and/or dist."""
import argparse
import gzip
import hashlib
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def ramdisk(path):
    image = path.read_bytes()
    if len(image) < 4096:
        raise ValueError("Truncated boot header")
    if image[:8] == b"ANDROID!" and struct.unpack_from("<I", image, 40)[0] == 4:
        start = 4096
        size = struct.unpack_from("<I", image, 12)[0]
    elif image[:8] == b"VNDRBOOT" and struct.unpack_from("<I", image, 8)[0] == 4:
        page = struct.unpack_from("<I", image, 12)[0]
        header = struct.unpack_from("<I", image, 2096)[0]
        if page not in (2048, 4096, 8192, 16384) or header != 2128:
            raise ValueError("Unexpected vendor boot header")
        start = ((header + page - 1) // page) * page
        size = struct.unpack_from("<I", image, 24)[0]
    else:
        raise ValueError(f"Expected v4 init_boot or vendor_kernel_boot: {path}")
    if not size or start + size > len(image):
        raise ValueError("Missing or truncated ramdisk")
    data = image[start:start+size]
    if data.startswith(b"\x1f\x8b"):
        return gzip.decompress(data)
    if data.startswith(b"070701"):
        return data
    return subprocess.check_output(["lz4", "-dc"], input=data)


def modules(data):
    offset = 0
    while offset < len(data):
        if data[offset:offset+6] != b"070701":
            raise ValueError(f"Bad newc header at {offset}")
        fields = [int(data[i:i+8], 16) for i in range(offset+6, offset+110, 8)]
        size, length = fields[6], fields[11]
        end = offset + 110 + length
        pos = (end + 3) & ~3
        if length < 1 or pos+size > len(data) or data[end-1]:
            raise ValueError("Truncated cpio entry")
        name = data[offset+110:end-1].decode()
        if name == "TRAILER!!!":
            return
        if name.endswith(".ko") and stat.S_ISREG(fields[1]):
            yield Path(name).name, data[pos:pos+size]
        offset = (pos+size+3) & ~3
    raise ValueError("Missing newc trailer")


def firmware(path):
    if path.suffix.lower() != ".zip":
        yield from modules(ramdisk(path))
        return
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != "857f0cec92b68893942b0dbaf44d26e43617be1ab4639b896268260f379555bf":
        raise ValueError("Expected the verified panther CP3A.261005.002.A1 factory ZIP")
    with tempfile.TemporaryDirectory(dir=ROOT/".build") as d:
        inner = Path(d)/"image.zip"
        image = Path(d)/"vendor_kernel_boot.img"
        with zipfile.ZipFile(path) as outer:
            name, = [n for n in outer.namelist() if Path(n).name.lower() ==
                     "image-panther-cp3a.261005.002.a1.zip"]
            with outer.open(name) as src, inner.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        with zipfile.ZipFile(inner) as archive:
            image.write_bytes(archive.read("vendor_kernel_boot.img"))
        yield from modules(ramdisk(image))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--dest", type=Path, default=ROOT/".build/inputs/modules")
    args = parser.parse_args()
    expected = {name: digest for digest, name in (
        line.split() for line in (ROOT/"baselines/modules.sha256").read_text().splitlines())}
    (ROOT/".build").mkdir(exist_ok=True)
    found = {}
    for src in args.inputs:
        if src.is_dir():
            entries = ((name, (src/name).read_bytes()) for name in expected if (src/name).is_file())
        else:
            entries = firmware(src)
        accepted = 0
        for name, data in entries:
            if name in expected and hashlib.sha256(data).hexdigest() == expected[name]:
                found[name] = data
                accepted += 1
        print(f"{src}: {accepted} matching modules")
    if expected.keys() - found.keys():
        raise SystemExit("Missing or mismatched: " + ", ".join(sorted(expected.keys()-found.keys())))
    dest = args.dest
    if dest.exists() or dest.is_symlink():
        raise SystemExit(f"Refusing to replace {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/"modules"
        stage.mkdir()
        for name, data in found.items():
            (stage/name).write_bytes(data)
        stage.rename(dest)
    print(f"Verified {len(found)} modules in {dest}")


if __name__ == "__main__":
    main()
