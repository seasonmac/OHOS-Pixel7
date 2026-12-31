"""Build and verify a full panther image set from the validated video baseline."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from phone162 import ROOT, avb, geometry, require, super_image
from phone_p0 import debug, digest, install
from rs_incremental import require_hash, snapshot

COMPAT = '/system/lib64/compat'
SOHU = COMPAT + '/sohu'
MIF = '/system/lib64/appspawn/common/libappspawn_common.z.so'
RCP = '/system/etc/abc/collaboration/rcp.abc'
SANDBOX = '/system/etc/sandbox/appdata-sandbox.json'
HTTP = '/system/lib64/module/net/libhttp.z.so'
CURL = '/system/lib64/platformsdk/libcurl_shared_http3.z.so'


def overlay(system, payload, hashes):
    require(payload.keys() == hashes.keys(), 'payload list')
    for name, src in payload.items():
        require_hash(src, hashes[name])
    before = snapshot(system)
    expected = dict(before)
    additions = {SOHU + '/libhttp.z.so': HTTP, SOHU + '/libcurl_shared_http3.z.so': CURL}
    require(set(payload) - set(before) == additions.keys(), 'new files')
    template = before['/system/lib64/module/net']
    require(template[:5] == ('dir', None, 0o755, 0, 0), 'directory template')
    changes = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        label = 'u:object_r:system_lib_file:s0'
        (work/'label').write_bytes(label.encode() + b'\x00')
        commands = []
        for folder in (COMPAT, SOHU):
            require(folder not in before, folder)
            commands.extend([f'mkdir {folder}', f'sif {folder} mode 040755',
                             f'sif {folder} uid 0', f'sif {folder} gid 0',
                             f'ea_set -f label {folder} security.selinux'])
            expected[folder] = template
        for path, src in payload.items():
            kind, _, mode, uid, gid, attrs = before[additions.get(path, path)]
            require(kind == 'file' and len(attrs) == 1 and 'security.selinux' in attrs[0], path)
            context = attrs[0].split('"')[1].split('\\')[0]
            dst = work/path[1:]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            changes[path] = dict(mode=oct(0o100000 | mode), uid=uid, gid=gid,
                                 label=context, sha256=hashes[path])
            expected[path] = (kind, hashes[path], mode, uid, gid, attrs)
        debug(system, commands, work, True)
        install(system, 'system', work, changes, additions=additions)
    actual = snapshot(system)
    require(actual == expected, 'unexpected file or metadata change')
    return dict(changes=changes, entries=len(actual), directories=[COMPAT, SOHU])


def build(base, lp, covers, spawn, transport, codec, dest):
    pins = json.loads((ROOT/'baselines/video-rollup.json').read_text())
    require_hash(lp, pins['lp'])
    data = lp.read_bytes()
    geo = geometry(data)
    dest.mkdir()
    for name, sha in pins['base'].items():
        require_hash(base/name, sha)
        shutil.copyfile(base/name, dest/name)
        require_hash(dest/name, sha)
    boot = (dest/'boot.img').read_bytes()
    _, desc = avb(boot, 'boot')
    require(desc in (dest/'vbmeta.img').read_bytes(), 'boot descriptor')
    require(geo['cmdline_fragment'].encode() in boot[:4096], 'boot geometry')
    payload = {
        '/system/lib64/libfcodec.z.so': codec,
        MIF: spawn/'candidate/libappspawn_common.z.so',
        RCP: covers/'rcp.abc',
        SANDBOX: covers/'appdata-sandbox.json',
        SOHU + '/libhttp.z.so': covers/'candidate/libhttp.z.so',
        SOHU + '/libcurl_shared_http3.z.so': transport,
    }
    report = overlay(dest/'system.img', payload, pins['files'])
    subprocess.run(['e2fsck', '-fn', dest/'vendor.img'], check=True)
    super_image(dest, data, geo)
    report['layout'] = geo
    (dest/'rollup.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
    (dest/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(dest.glob('*.img'))))
    print('verified full image set', report['entries'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base', 'lp', 'covers', 'spawn', 'transport', 'codec', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
