"""Stage a panther-only GNSS framework candidate without editing the source tree."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

SOURCE = Path('base/location/location/services/location_gnss/gnss/source/gnss_ability.cpp')
PIN = '31a10e85f0af933cfdb36c78a809f7404a838e502b2756f822c4b03da236f4b8'
PATCH = Path(__file__).with_name('session.patch').resolve()
SESSION_SOURCE = '61bd8f7623a27c22534929b3abf964797e1f560ee9588ce3db47a99f44b91bb8'
RECOVERY_SOURCE = '1cda35640928c2cc3cf2163502cc754f1b2c8a47f3da77c455fb2f0b89f09954'


def patch_series(recover_stop):
    yield PATCH, SESSION_SOURCE
    if recover_stop:
        yield PATCH.with_name('stop_recovery.patch'), RECOVERY_SOURCE


def stage(root, output, product, recover_stop=False):
    if product != 'panther' or output.exists() or output.is_symlink() or output.resolve().is_relative_to(root.resolve()):
        raise ValueError('requires panther and a fresh output outside the input tree')
    data = (root/SOURCE).read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError('wrong GNSS framework revision')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tree = Path(tmp)/'candidate'
        (tree/SOURCE).parent.mkdir(parents=True)
        (tree/SOURCE).write_bytes(data)
        for patch, expected in patch_series(recover_stop):
            subprocess.run(['patch', '-p1', '-f', '-F0', '-i', patch], cwd=tree, check=True)
            if hashlib.sha256((tree/SOURCE).read_bytes()).hexdigest() != expected:
                raise ValueError('unexpected source after '+patch.name)
        tree.rename(output)
    return output/SOURCE


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product', choices=['panther'], required=True)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--recover-stop', action='store_true')
    args = parser.parse_args()
    print(stage(args.root, args.output, args.product, args.recover_stop))
