"""Opt-in panther-only staging. Never patch the baseline or invoke a build."""
from pathlib import Path
import argparse
import hashlib
import shutil
import subprocess
import tempfile

TARGET = Path('drivers/peripheral/location/gnss/hdi_service')
PATCH = Path(__file__).with_name('gnss-death.patch').resolve()
INPUTS = {
    'gnss_interface_impl.cpp': '496452bb22b609bcd2e078d4fc32afd57f3c609eb08c68537e92da4fcb1eb031',
    'gnss_interface_impl.h': '9de3605d8cd0ed8ec7ec8ba1b2cdf6991756894a22d7de579d579ce86d2e6184',
}


def stage(root, out, product):
    src = root/TARGET
    if product != 'panther' or out.exists() or out.is_symlink() or out.resolve().is_relative_to(src.resolve()):
        raise ValueError('requires panther and a new, separate staging directory')
    for name, sha in INPUTS.items():
        path = src/name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError('source mismatch '+name)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'copy'
        shutil.copytree(src, dest/TARGET)
        # Patch only this private copy. Require exact context on both files.
        for patch in (PATCH, PATCH.with_name('interval.patch')):
            subprocess.run(['patch', '-p1', '-f', '-F0', '-i', patch], cwd=dest, check=True)
        for name, sha in INPUTS.items():
            if hashlib.sha256((dest/TARGET/name).read_bytes()).hexdigest() == sha:
                raise ValueError('source unchanged '+name)
        dest.rename(out)
    return out/TARGET


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product', choices=['panther'], required=True)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    print(stage(args.root, args.out, args.product))
