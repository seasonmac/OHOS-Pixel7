#!/usr/bin/env python3
"""Populate a private wheel directory for Taihe without installing packages."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

WHEELS = (
    ("typing-extensions", "4.13.2", "a439e7c04b49fec3e5d3e2beaa21755cadbbdc391694e28ccdd36ca4a1408f8c"),
    ("antlr4-python3-runtime", "4.11.1", "ff1954eda1ca9072c02bf500387d0c86cb549bef4dbb3b64f39468b547ec5f6b"),
    ("setuptools", "80.0.0", "a38f898dcd6e5380f4da4381a87ec90bd0a7eec23d204a5552e80ee3cab6bd27"),
)


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--proto", "=https", "--retry", "3",
                                    "--max-time", "120", url])


def prepare(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for package, version, sha in WHEELS:
        name = f"{package.replace('-', '_')}-{version}-py3-none-any.whl"
        path = dest/name
        if path.exists():
            if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                raise SystemExit(f"Unexpected wheel content: {path}")
            continue
        metadata = json.loads(fetch(f"https://pypi.org/pypi/{package}/{version}/json"))
        url, = [item["url"] for item in metadata["urls"] if item["filename"] == name
                and item["digests"]["sha256"] == sha
                and item["url"].startswith("https://files.pythonhosted.org/")]
        data = fetch(url)
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"SHA-256 mismatch: {name}")
        with tempfile.NamedTemporaryFile(dir=dest, delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
    print("Verified Taihe wheels:", dest)


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1]/".build/wheels")
