"""Combine verified session recovery 27 with the broker12 receiver, offline."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

if __package__:
    from .session_super import BASELINE, recovery
else:
    from session_super import BASELINE, recovery
from phone162 import PARTS, geometry, require, super_image
from phone_p0 import digest
from rs_incremental import require_hash

INPUT = {**recovery.baseline,
         'system.img': '46e35166f9ec14ef1e7e091f8cf6d14c21b3ced45354488eaab9e47d0ed6230c',
         'super.img': '0914f0aba52fc6e343c631ea0dd1fb139c49180d9c81a47b4eaa0ac5e3428347'}


def build(current, vendor, lp, dest):
    require(not dest.exists() and not dest.is_symlink(), 'destination exists')
    for name, sha in INPUT.items():
        require_hash(lp if name == 'lp.bin' else current/name, sha)
    require_hash(vendor, BASELINE['vendor.img'])
    data = lp.read_bytes()
    geo = geometry(data)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/'images'
        out.mkdir()
        for part in PARTS:
            name = part+'.img'
            shutil.copyfile(vendor if part == 'vendor' else current/name, out/name)
        super_image(out, data, geo)
        result = {p.name: digest(p) for p in sorted(out.glob('*.img'))}
        for part in PARTS:
            name = part+'.img'
            expected = BASELINE if part == 'vendor' else INPUT
            require(result[name] == expected[name], name)
        require_hash(lp, INPUT['lp.bin'])
        report = dict(source='gnss-recovery-super27', vendor='gnss-broker-super12', input=INPUT,
                      output=result, geometry=geo, device_tested=False)
        (out/'super.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
        (out/'SHA256SUMS').write_text(''.join(f'{sha}  {name}\n' for name, sha in result.items()))
        out.rename(dest)
        print(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'vendor', 'lp', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
