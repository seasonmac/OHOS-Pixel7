#!/usr/bin/env python3
"""Check installed content, including the ramdisk and the actual super extents."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reader", ROOT/"scripts/import-modules.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def check(cond, message):
    if not cond:
        raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_super(raw, layout, bundle):
    with raw.open("rb") as fp:
        for name in ("system", "vendor", "system_dlkm", "vendor_dlkm"):
            image = bundle/(name+".img")
            size = 0
            h = hashlib.sha256()
            for extent in layout["geometry"][name+"_a"]["extents"]:
                fp.seek(extent["offset"] * 512)
                left = extent["length"] * 512
                size += left
                while left > 0:
                    part = fp.read(min(left, 1024*1024))
                    check(part, f"Truncated super.img: {name}")
                    left -= len(part)
                    h.update(part)
            with image.open("rb") as source:
                check(size == image.stat().st_size and h.digest() ==
                      hashlib.file_digest(source, "sha256").digest(), f"Bad super extent: {name}")


def verify(bundle):
    layout = json.loads((bundle/"super-geometry.json").read_text())
    with (bundle/"boot.img").open("rb") as fp:
        header = fp.read(4096)
    check(layout["cmdline_fragment"].encode() in header, "Incorrect boot geometry")
    members = dict(reader.modules(reader.ramdisk(bundle/"init_boot.img")))
    expected = {n: h for h, n in (line.split() for line in
                (ROOT/"baselines/modules.sha256").read_text().splitlines())}
    check({n: digest(b) for n, b in members.items()} == expected, "Wrong init_boot module set")
    with tempfile.TemporaryDirectory(dir=bundle.parent) as d:
        tmp = Path(d)

        def read(image, path):
            dest = tmp/"extracted"
            dest.unlink(missing_ok=True)
            subprocess.run(["debugfs", "-R", f"dump {path} extracted", str(bundle/image)],
                           cwd=tmp, check=True, stderr=subprocess.PIPE)
            check(dest.is_file(), f"Missing {path} in {image}")
            return dest.read_bytes()

        for p in (ROOT/"device/board/google/panther/cfg").iterdir():
            if p.is_file():
                check(read("vendor.img", "/etc/"+p.name) == p.read_bytes(), f"Wrong vendor file: {p}")
        manifest = ROOT / "baselines/panther-usf.sha256"
        if manifest.exists():
            def vendor_stat(name):
                return subprocess.check_output(
                    ["debugfs", "-R", "stat /" + name, str(bundle/"vendor.img")],
                    text=True, stderr=subprocess.PIPE)
            for binary in ("bridge", "linker64"):
                link = vendor_stat("bin/panther_usf/" + binary)
                check(f'Fast link dest: "../panther_usf_{binary}"' in link, f"Wrong USF link: {binary}")
                stat = vendor_stat("bin/panther_usf_" + binary)
                check("Type: regular" in stat and "Mode:  0755" in stat, f"Wrong permissions: {binary}")
            for line in manifest.read_text().splitlines():
                expected_hash, name = line.split()
                if name.startswith("bin/panther_usf/"):
                    name = "bin/panther_usf_" + Path(name).name
                if name == "panther_usf/libc.so":
                    stat = vendor_stat(name)
                    check('Fast link dest: "libpanther_bionic.so"' in stat, "Invalid private Bionic link")
                    name = "panther_usf/libpanther_bionic.so"
                check(digest(read("vendor.img", "/" + name)) == expected_hash, f"USF mismatch: {name}")
            for module in (ROOT / "baselines/panther-usf.modules").read_text().splitlines():
                check(b"vermagic=6.1.124-android14-11 " in read("vendor.img", "/modules/" + module),
                      f"Incompatible USF module: {module}")
            rules = read("system.img", "/system/etc/ueventd.config")
            for node in ("usf", "usf.non_wake_up"):
                check(f"/dev/acd-com.google.{node} 0660 root sensor".encode() in rules, f"Missing rule: {node}")
        hdcd = read("system.img", "/system/etc/init/hdcd.cfg")
        check(b"u:r:su:s0" in hdcd and len(hdcd.splitlines()) == 167, "Unexpected hdcd variant")
        tool = os.getenv("SIMG2IMG", ROOT/".build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/simg2img")
        subprocess.run([tool, bundle/"super.img", tmp/"raw"], check=True)
        check_super(tmp/"raw", layout, bundle)
    print("PASS: boot geometry, init_boot modules, vendor files, hdcd and four super partitions")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
