"""Offline only. Add the session-state candidate to the verified broker12 image."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'hdi'))
from broker_super import BASE, image
from rs_incremental import snapshot

BASELINE = {**BASE,
            'vendor.img': '8d40f343813df1b430c7785429dc19116110d9f33ec2db9371d94dd493bdbafe',
            'super.img': '91bb7d90105f65c17ac84fa5828d67eb3b48e8065680564a0987e24d4a7baeff'}
PATH = '/system/lib64/liblbsservice_gnss.z.so'
STOCK = '9511eb00aec0d67dc9b216bc6131db7d0f883fe98761a87904b814fb423ec3a0'
CANDIDATE = '888c26fb603ab94e43ae2be2f43474185d2595be8a9333c898fd4880731deae4'


def compare(before, after):
    delta = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    image.require(delta == {PATH}, 'unexpected system changes '+str(sorted(delta)[:6]))
    image.require(before.get(PATH, ())[:5] == ('file', STOCK, 0o644, 0, 0), 'wrong stock GNSS')
    image.require(after.get(PATH) == ('file', CANDIDATE, *before[PATH][2:]), 'wrong GNSS payload or metadata')


def build(current, lp, library, dest):
    image.require(not dest.exists() and not dest.is_symlink(), 'destination exists')
    image.require_hash(library, CANDIDATE)
    for name, sha in BASELINE.items():
        image.require_hash(lp if name == 'lp.bin' else current/name, sha)
    data = lp.read_bytes()
    geometry = image.geometry(data)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/'images'
        out.mkdir()
        for part in image.PARTS:
            name = part+'.img'
            shutil.copyfile(current/name, out/name)
            image.require_hash(out/name, BASELINE[name])
        system = out/'system.img'
        before = snapshot(system)
        src = Path(tmp)/PATH[1:]
        src.parent.mkdir(parents=True)
        shutil.copyfile(library, src)
        entry = dict(mode='0o100644', uid=0, gid=0, sha256=CANDIDATE, label='u:object_r:system_lib_file:s0')
        image.install(system, 'system', Path(tmp), {PATH: entry})
        compare(before, snapshot(system))
        image.super_image(out, data, geometry)
        result = {p.name: image.digest(p) for p in sorted(out.glob('*.img'))}
        image.require({k for k, v in result.items() if BASELINE.get(k) != v} == {'system.img', 'super.img'},
                      'partition difference')
        image.require_hash(lp, BASELINE['lp.bin'])
        report = dict(source='gnss-broker-super12', input=BASELINE, output=result, geometry=geometry,
                      device_tested=False, system_changes={PATH: CANDIDATE})
        (out/'super.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
        (out/'SHA256SUMS').write_text(''.join(f'{sha}  {name}\n' for name, sha in result.items()))
        out.rename(dest)
        print('super.img', result['super.img'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('current', 'lp', 'library', 'dest'):
        parser.add_argument(arg, type=Path)
    build(**vars(parser.parse_args()))
