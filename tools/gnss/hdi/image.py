"""Assemble a three-entry HDI registration trial from the pinned rcp01 baseline."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
from phone162 import PARTS, geometry, require, super_image
from phone_p0 import debug, digest, install
from rs_incremental import BASE, require_hash

INPUT = dict(BASE, **{
    'system.img': '3b5a2ed7b262564ac59dd4ef839763744fa884852df81ed54c1698ddaf23e8f1',
    'vendor.img': '3464ace5c544a5bf88fd54220bb9312548fd988a221609a95c2e0ab0e447ea88',
    'super.img': 'ed5ec3b62b1f9613be0f7bd95dc64e1a5576eba245afa4358c6bb0421ab71e0f',
})
ADAPTER = '/vendor/lib64/vendorGnssAdapter.so'
PAYLOAD = {
    ADAPTER: 'ee2288ae8a97435d976f980c243f615607b856fe21c1d1c88b5c00184a5079b6',
    '/vendor/etc/hdfconfig/hdf_default.hcb': '0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99',
    '/vendor/etc/init/hdf_devhost.cfg': '64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814',
}


def snapshot(img):
    # The existing rs_incremental.snapshot scans /system only. The vendor
    # filesystem is mounted at its own root, including vendor symlinks.
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        root = work/'vendor'
        root.mkdir()
        debug(img, ['rdump / vendor'], work)
        entries = {}
        for f in [root, *root.rglob('*')]:
            path = '/'+str(f.relative_to(work))
            if f.is_symlink():
                entries[path] = ('link', str(f.readlink()))
            elif f.is_dir():
                entries[path] = ('dir', None)
            else:
                entries[path] = ('file', digest(f))
        require(all(re.fullmatch(r'/[A-Za-z0-9/_.+@:=,-]+', name) for name in entries), 'vendor path')
        commands = ['stat '+(name[7:] or '/') for name in sorted(entries)]
        stats = debug(img, commands, work).split('debugfs: stat ')[1:]
        for name, info in zip(sorted(entries), stats, strict=True):
            require(info.splitlines()[0] == (name[7:] or '/'), 'vendor stat '+name)
            mode = re.search(r'Mode:\s+([0-7]+)', info)
            ids = re.search(r'User:\s+(\d+)\s+Group:\s+(\d+)', info)
            attrs = tuple(sorted(line.strip() for line in info.splitlines() if 'security.' in line))
            entries[name] += (int(mode[1], 8), *map(int, ids.groups()), attrs)
        return entries


def compare(before, after):
    require(set(after) - set(before) == {ADAPTER}, 'unexpected vendor additions')
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    require(changed == set(PAYLOAD), 'unexpected vendor differences '+str(sorted(changed)[:8]))
    for path, sha in PAYLOAD.items():
        require(after[path][:5] == ('file', sha, 0o644, 0, 0), 'wrong image data '+path)
        if path != ADAPTER:
            require(before[path][2:] == after[path][2:], 'metadata changed '+path)
        label = 'vendor_lib_file' if path == ADAPTER else 'vendor_etc_file'
        require('u:object_r:'+label+':s0' in str(after[path][5]), 'wrong label '+path)


def build(current, lp, adapter, config, dest):
    require(not dest.exists() and not dest.is_symlink(), 'output exists')
    for name, sha in INPUT.items():
        require_hash(lp if name == 'lp.bin' else current/name, sha)
    data = lp.read_bytes()
    geo = geometry(data)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = work/'images'
        out.mkdir()
        overlay = {}
        for path, sha in PAYLOAD.items():
            src = adapter if path == ADAPTER else config/Path(path).name
            require_hash(src, sha)
            target = work/path[1:]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
            label = 'vendor_lib_file' if path == ADAPTER else 'vendor_etc_file'
            overlay[path] = dict(mode='0o100644', uid=0, gid=0, sha256=sha,
                                 label='u:object_r:'+label+':s0')
        for part in PARTS:
            name = part+'.img'
            shutil.copyfile(current/name, out/name)
            require_hash(out/name, INPUT[name])
        vendor = out/'vendor.img'
        subprocess.run(['e2fsck', '-fn', vendor], check=True, capture_output=True)
        before = snapshot(vendor)
        require(ADAPTER not in before, 'existing vendor adapter')
        install(vendor, 'vendor', work, overlay, additions={ADAPTER})
        after = snapshot(vendor)
        compare(before, after)
        print('vendor entries', len(before), len(after), flush=True)
        for path in sorted(PAYLOAD):
            print(path, after[path], flush=True)
        super_image(out, data, geo)
        hashes = {p.name:digest(p) for p in sorted(out.glob('*.img'))}
        for part in PARTS:
            if part != 'vendor':
                require(hashes[part+'.img'] == INPUT[part+'.img'], 'unexpected '+part+' change')
        (out/'SHA256SUMS').write_text(''.join(f'{h}  {p}\n' for p,h in hashes.items()))
        report = dict(source='rcp01', input=INPUT, output=hashes,
                      before_entries=len(before), after_entries=len(after),
                      changes={p:dict(before=before.get(p), after=after[p]) for p in PAYLOAD},
                      geometry=geo, device_tested=False)
        (out/'gnss.json').write_text(json.dumps(report, indent=2)+'\n')
        out.rename(dest)
    print('super.img', hashes['super.img'])


if __name__ == '__main__':
    if len(sys.argv) != 6:
        sys.exit('usage: image.py CURRENT LP_BIN ADAPTER CONFIG_DIR DEST')
    build(*map(Path, sys.argv[1:]))
