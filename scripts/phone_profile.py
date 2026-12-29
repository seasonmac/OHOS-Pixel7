"""Rebuild the full Pixel 7 phone image set on the pinned six-player release."""
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from phone162 import ROOT, avb, geometry, require, super_image
from phone_p0 import debug, digest, install
from rs_incremental import require_hash, snapshot

PARA = '/system/etc/param/ohos.para'
FW = '/system/etc/param/appfwk.para'
LD = '/system/lib/ld-musl-aarch64.so.1'
INFO = '/system/lib64/module/libdeviceinfo.z.so'
RT = '/system/lib64/platformsdk/libruntime.z.so'
CODEC = '/system/lib64/libfcodec.z.so'
PRODUCT = {'model': 'Pixel 7', 'name': 'Pixel 7', 'brand': 'Google',
           'manufacturer': 'Google', 'devicetype': 'phone'}
# The distribution uses the actual platform patch level, not a vendor's patch.
EXTRA = {'const.window.multiWindowUIType': 'HandsetSmartWindow',
         'const.product.os.dist.name': 'OpenHarmony',
         'const.product.os.dist.version': '7.0.0',
         'const.product.os.dist.apiversion': '260000',
         'const.product.os.dist.apiname': '26.0.0',
         'const.product.os.dist.releasetype': 'Release'}


def configure(text, changes, additions):
    for key, value in changes.items():
        text, count = re.subn(r'(?m)^' + re.escape(key) + r'[ \t]*=.*$', key + '=' + value, text)
        require(count == 1, 'missing or duplicate ' + key)
    for key, value in additions.items():
        require(not re.search(r'(?m)^' + re.escape(key) + r'\s*=', text), key)
        text = text.rstrip('\n') + '\n' + key + '=' + value + '\n'
    return text


def abi(lib):
    def read(*args):
        return subprocess.check_output(['readelf', '-W', *args, lib], text=True).splitlines()
    deps = [s.split(']', 1)[0].split('[')[1] for s in read('-d') if '(NEEDED)' in s or '(SONAME)' in s]
    exports = sorted(tuple(row[3:6]+row[7:]) for line in read('--dyn-syms')
                     if len(row := line.split()) >= 8 and row[0][:-1].isdigit() and row[6] != 'UND')
    require(exports and deps, str(lib))
    return deps, exports


def build(base, product, work):
    pins = json.loads((ROOT/'baselines/phone-profile.json').read_text())
    dest = work/'images'
    dest.mkdir()
    for name, sha in pins['base'].items():
        require_hash(base/name, sha)
        if name != 'super.img':
            shutil.copyfile(base/name, dest/name)
            require_hash(dest/name, sha)
    with (base/'super.img').open('rb') as stream:
        stream.seek(40)
        data = stream.read(405504)
    lp = dest/'lp.bin'
    lp.write_bytes(data)
    require_hash(lp, pins['lp'])
    geo = geometry(data)
    boot = (dest/'boot.img').read_bytes()
    require(avb(boot, 'boot')[1] in (dest/'vbmeta.img').read_bytes(), 'boot descriptor')
    require(geo['cmdline_fragment'].encode() in boot[:4096], 'geometry')
    image = dest/'system.img'
    before = snapshot(image)
    expected = dict(before)
    stage = work/'payload'
    stage.mkdir()
    debug(image, ['dump '+name+' '+Path(name).name for name in pins['input']], stage)
    for path, sha in pins['input'].items():
        require_hash(stage/Path(path).name, sha)
    for path, changes, additions in [
        (PARA, {'const.product.'+k: v for k, v in PRODUCT.items()}, EXTRA),
        (FW, {'const.max_native_child_process': '5'}, {})]:
        f = stage/path[1:]
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(configure((stage/f.name).read_text(), changes, additions))
    for path, src in [(LD, work/'lib/gles/libc.so'), (INFO, product/'startup/init/libdeviceinfo.z.so'),
                      (RT, work/'map/libruntime.z.so'), (CODEC, work/'portrait/libfcodec.z.so')]:
        f = stage/path[1:]
        f.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, f)
        require(abi(stage/f.name) == abi(f), 'ABI drift '+path)
    changes = {}
    for path in pins['input']:
        kind, old, mode, uid, gid, attrs = before[path]
        sha = digest(stage/path[1:])
        require(kind == 'file' and old != sha and len(attrs) == 1 and 'security.selinux' in attrs[0], path)
        label = attrs[0].split('"')[1].split('\\')[0]
        changes[path] = dict(mode=oct(0o100000 | mode), uid=uid, gid=gid, label=label, sha256=sha)
        expected[path] = (kind, sha, mode, uid, gid, attrs)
    require({k:v['sha256'] for k,v in changes.items()} == pins['output'], 'payload hash mismatch')
    install(image, 'system', stage, changes)
    require(snapshot(image) == expected, 'unexpected file or metadata change')
    subprocess.run(['e2fsck', '-fn', dest/'vendor.img'], check=True)
    super_image(dest, data, geo)
    report = dict(layout=geo, changes=changes, entries=len(before))
    (dest/'profile.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    (dest/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(dest.glob('*.img'))))
    print('verified full image set', len(before), len(changes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'product', 'work'):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
