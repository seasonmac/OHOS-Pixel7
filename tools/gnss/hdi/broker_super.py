"""Build and re-read a panther sparse super trial. Never access a device."""
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import broker_image as broker
else:
    import broker_image as broker

image = broker.image
BASE = {name: sha for name, sha in image.INPUT.items() if name in ('lp.bin', 'system.img',
                                                                  'system_dlkm.img', 'vendor_dlkm.img')}
BASE.update({'vendor.img': broker.BASE,
             'super.img': '094ccf0484874d4fd49be5df7a6aeba7f0c52683922aef427baec239632524eb'})


def build(current, lp, package, dest):
    image.require(not dest.exists() and not dest.is_symlink(), 'destination exists')
    for name, expected in BASE.items():
        image.require_hash(lp if name == 'lp.bin' else current/name, expected)
    metadata = lp.read_bytes()
    geometry = image.geometry(metadata)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/'trial'
        broker.build(current/'vendor.img', package, out)
        changes = json.loads((out/'broker.json').read_text())
        for part in image.PARTS:
            name = part+'.img'
            if part != 'vendor':
                shutil.copyfile(current/name, out/name)
                image.require_hash(out/name, BASE[name])
        image.super_image(out, metadata, geometry)
        result = {p.name: image.digest(p) for p in sorted(out.glob('*.img'))}
        expected = {**BASE, 'vendor.img': changes['output']}
        for part in image.PARTS:
            name = part+'.img'
            image.require(result[name] == expected[name], 'unexpected output '+name)
        image.require(result['super.img'] != BASE['super.img'], 'unchanged super')
        image.require_hash(lp, BASE['lp.bin'])
        (out/'SHA256SUMS').write_text(''.join(f'{sha}  {name}\n' for name, sha in result.items()))
        report = dict(source='gnss01', input=BASE, output=result, geometry=geometry,
                      device_tested=False, changed_partitions=['vendor_a'], manual_serve=True)
        (out/'super.json').write_text(json.dumps(report, sort_keys=True, indent=2)+'\n')
        out.rename(dest)
        print('super.img', result['super.img'])


if __name__ == '__main__':
    if len(sys.argv) != 5:
        sys.exit('usage: broker_super.py GNSS01 LP_BIN BROKER_PACKAGE_ROOT DEST')
    build(*map(Path, sys.argv[1:]))
