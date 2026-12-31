"""Build matched rollback and RenderService-only sparse super images from P0 readback."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from phone162 import PARTS, geometry, super_image
from phone_p0 import debug, digest, install

RS = '/system/lib64/librender_service.z.so'
BEFORE = 'ecf74fa94355ad16bd70f791bf340ef4b37cfde1ebafec90bb80ed8369941b42'
AFTER = 'ec0a867637dbb2b9e924eaf7ad229e39fc09178469d6ff5e8a8b47b539764e1b'
BASE = {
    'lp.bin': '240b5da778df6722a8872094f213146c9746a73ace923cb436f02692db6afa51',
    'system.img': '70c9ea65df2c4e515f52a2c76d00bcbf67b7e19c01c0d0a38aacee52488934ff',
    'vendor.img': 'f54994875cbf338464f63127c7871b6e3db591a3fa8102a9efc227fd1d2cc5a8',
    'system_dlkm.img': '1c69af179e5ff2512a874a15e6f98494a22f20c84c79963bdf3de87fab487b29',
    'vendor_dlkm.img': '191786064281571597aa6402438b0385162c9ddc56f7bb12d12bfe5d05334e35',
}


def require_hash(path, expected):
    if path.is_symlink() or not path.is_file() or digest(path) != expected:
        raise ValueError(f'Unexpected input {path}')


def snapshot(img):
    import re
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        debug(img, ['rdump /system .'], work)
        files = {}
        for path in (work/'system').rglob('*'):
            name = '/'+str(path.relative_to(work))
            if path.is_symlink():
                files[name] = ('link', str(path.readlink()))
            elif path.is_dir():
                files[name] = ('dir', None)
            else:
                files[name] = ('file', digest(path))
        if not all(re.fullmatch(r'/[A-Za-z0-9/_.+@:=,-]+', p) for p in files):
            raise ValueError('Unexpected filesystem name')
        stats = debug(img, ['stat '+p for p in sorted(files)], work).split('debugfs: stat ')[1:]
        result = {}
        for name, data in zip(sorted(files), stats, strict=True):
            if data.splitlines()[0] != name:
                raise ValueError(name)
            mode = re.search(r'Mode:\s+([0-7]+)', data)
            ids = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)', data)
            attrs = tuple(sorted(line.strip() for line in data.splitlines() if 'security.' in line))
            result[name] = (*files[name], int(mode[1], 8), *map(int, ids.groups()), attrs)
        return result


def compare(before, after):
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if changed != [RS] or before.get(RS, ())[:2] != ('file', BEFORE) or after.get(RS, ())[:2] != ('file', AFTER):
        raise ValueError(f'Unexpected changes {changed[:8]}')
    if before[RS][2:] != after[RS][2:] or before[RS][2:5] != (0o644, 0, 0):
        raise ValueError('RenderService metadata changed')


def build(stock, library, dest):
    require_hash(library, AFTER)
    for name, sha in BASE.items():
        require_hash(stock/name, sha)
    data = (stock/'lp.bin').read_bytes()
    geo = geometry(data)
    dest.mkdir(mode=0o700)
    for kind in ['rollback', 'candidate']:
        out = dest/kind
        out.mkdir()
        for part in PARTS:
            name = part+'.img'
            shutil.copyfile(stock/name, out/name)
            require_hash(out/name, BASE[name])
        img = out/'system.img'
        if kind == 'rollback':
            subprocess.run(['e2fsck', '-fn', img], check=True)
            before = snapshot(img)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp)/RS[1:]
                src.parent.mkdir(parents=True)
                shutil.copyfile(library, src)
                entry = dict(mode='0o100644', uid=0, gid=0, sha256=AFTER,
                             label='u:object_r:system_lib_file:s0')
                install(img, 'system', Path(tmp), {RS: entry})
            compare(before, snapshot(img))
        super_image(out, data, geo)
        hashes = {p.name: digest(p) for p in sorted(out.glob('*.img'))}
        (out/'SHA256SUMS').write_text(''.join(f'{h}  {p}\n' for p,h in hashes.items()))
        print(kind, hashes, flush=True)
    (dest/'verified.json').write_text(json.dumps(dict(entries=len(before), path=RS, old=BEFORE,
        new=AFTER, base=BASE, geometry=geo), indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['stock', 'library', 'dest']:
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
