"""Build the USB runtime PM update on gnss-receiver28. No device access."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.gnss.hdi import image

INPUT = {
    'lp.bin': image.INPUT['lp.bin'],
    'super.img': '229ad01ffa10b36346ac92eb6d0e6d83905301bb436dff408a8b63e5b42fa118',
    'system.img': '46e35166f9ec14ef1e7e091f8cf6d14c21b3ced45354488eaab9e47d0ed6230c',
    'vendor.img': '8d40f343813df1b430c7785429dc19116110d9f33ec2db9371d94dd493bdbafe',
    'system_dlkm.img': image.INPUT['system_dlkm.img'],
    'vendor_dlkm.img': image.INPUT['vendor_dlkm.img'],
}
PATH = '/vendor/etc/panther-usb2.sh'
STOCK = '90167589f752659d38beb86620396bd4b49e346b998af209755a4f84ae2c6205'
SCRIPT = ROOT/'ports/phone/usb/panther-usb2.sh'


def compare(before, after, sha):
    image.require({k for k in before.keys() | after.keys() if before.get(k) != after.get(k)} == {PATH},
                  'unexpected vendor change')
    image.require(before[PATH][:5] == ('file', STOCK, 0o644, 0, 0), 'wrong original USB script')
    image.require(after[PATH] == ('file', sha, *before[PATH][2:]), 'changed metadata or payload')


def build(current, lp, dest):
    image.require(not dest.exists() and not dest.is_symlink(), 'destination exists')
    for name, sha in INPUT.items():
        image.require_hash(lp if name == 'lp.bin' else current/name, sha)
    data = lp.read_bytes()
    geo = image.geometry(data)
    subprocess.run(['sh', '-n', SCRIPT], check=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = work/'images'
        out.mkdir()
        for part in image.PARTS:
            name = part+'.img'
            shutil.copyfile(current/name, out/name)
            image.require_hash(out/name, INPUT[name])
        target = work/PATH[1:]
        target.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, target)
        sha = image.digest(target)
        vendor = out/'vendor.img'
        before = image.snapshot(vendor)
        # The actual receiver28 inode has no xattrs. Preserve that layout.
        image.require(before[PATH] == ('file', STOCK, 0o644, 0, 0, ()), 'wrong base inode')
        name = PATH[7:]
        image.debug(vendor, [f'rm {name}', f'write {PATH[1:]} {name}',
                             f'sif {name} mode 0100644', f'sif {name} uid 0',
                             f'sif {name} gid 0'], work, True)
        subprocess.run(['e2fsck', '-fn', vendor], check=True, capture_output=True)
        compare(before, image.snapshot(vendor), sha)
        image.super_image(out, data, geo)
        result = {p.name: image.digest(p) for p in sorted(out.glob('*.img'))}
        image.require({k for k, v in result.items() if v != INPUT[k]} == {'vendor.img', 'super.img'},
                      'unexpected partition changes')
        report = dict(source='gnss-receiver28', input=INPUT, output=result, geometry=geo,
                      vendor_changes={PATH: sha}, entries=len(before), device_tested=False)
        (out/'super.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
        (out/'SHA256SUMS').write_text(''.join(f'{v}  {k}\n' for k, v in result.items()))
        out.rename(dest)
        print(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'lp', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
