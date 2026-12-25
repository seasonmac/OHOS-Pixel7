"""Offline extraction of matching panther CP3A Trusty and Goodix inputs. Never execute them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from zipfile import ZipFile

if __package__:
    from .audit import inspect_elf
else:
    from audit import inspect_elf

FACTORY = '857f0cec92b68893942b0dbaf44d26e43617be1ab4639b896268260f379555bf'
LOADER = 'cloudripper-17.0-15902555'
TEE = 'Project: cloudripper, Build: 15729144, Built: 23:32:29 Jun 25 2026'
DEBUGFS = '/usr/local/opt/e2fsprogs/sbin/debugfs'
GOODIX = 'android.hardware.biometrics.fingerprint-service.goodix'
START = ('storageproxyd', 'trusty_apploader')
CONFIG = ('/build.prop', '/etc/init/hw/init.gs201.rc', '/etc/init/fingerprint-goodix.rc',
          '/etc/vintf/manifest/fingerprint-goodix.xml', '/firmware/g7.app')


def verify_boot(boot, info):
    if ('require version-bootloader='+LOADER).encode() not in info.splitlines():
        raise ValueError('wrong android-info bootloader')
    if (boot[:4] != b'FBPK' or struct.unpack_from('<III', boot, 4) != (2, 112, 104)
            or boot[32:100].split(b'\0')[0] != LOADER.encode()):
        raise ValueError('unexpected bootloader header')
    count, size = struct.unpack_from('<II', boot, 104)
    if size != len(boot) or 112 + count*104 > size:
        raise ValueError('bad FBPK size')
    offset, = [i for i in range(112, 112+104*count, 104)
               if boot[i+4:i+68].split(b'\0')[0] == b'tzsw']
    start, length = struct.unpack_from('<QQ', boot, offset+80)
    if start+length > size or not length:
        raise ValueError('bad tzsw range')
    tzsw = boot[start:start+length]
    versions = re.findall(rb'Project: cloudripper, Build: [ -~]+', tzsw)
    if versions != [TEE.encode()]:
        raise ValueError(f'unexpected Trusty build {versions!r}')
    return dict(bootloader=LOADER, trusty=TEE, bootloader_sha256=hashlib.sha256(boot).hexdigest(),
                tzsw_sha256=hashlib.sha256(tzsw).hexdigest())


def get(work, image, path):
    return subprocess.check_output([DEBUGFS, '-R', 'cat '+path, work/(image+'.img')],
                                   stderr=subprocess.DEVNULL)


def resolve(work, name):
    if not re.fullmatch(r'[a-zA-Z0-9_+.@-]+', name) or name in ('.', '..'):
        raise ValueError('invalid input name')
    candidates = [('vendor','/lib64/'), ('system','/system/lib64/'), ('runtime','/lib64/bionic/')]
    if name in START:
        candidates = [('vendor','/bin/')]
    elif name == GOODIX:
        candidates = [('vendor','/bin/hw/')]
    elif name == 'linker64':
        candidates = [('runtime','/bin/')]
    for image, folder in candidates:
        data = get(work, image, folder+name)
        if data.startswith(b'\x7fELF'):
            return image+':'+folder+name, data
    raise ValueError('missing dependency '+name)


def collect(factory, dest):
    if dest.exists() or dest.is_symlink():
        raise ValueError('output exists')
    with factory.open('rb') as src:
        if hashlib.file_digest(src, 'sha256').hexdigest() != FACTORY:
            raise ValueError('CP3A factory hash mismatch')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        out = work/'result'
        out.mkdir(mode=0o700)
        private = out/'private'
        private.mkdir(mode=0o700)
        with ZipFile(factory) as z:
            image, = [s for s in z.namelist() if Path(s).name.lower() == 'image-panther-cp3a.261005.002.a1.zip']
            loader, = [s for s in z.namelist() if Path(s).name == 'bootloader-panther-'+LOADER+'.img']
            with z.open(image) as sub, ZipFile(sub) as inner:
                report = verify_boot(z.read(loader), inner.read('android-info.txt'))
                print(report, flush=True)
                for name in ('vendor.img', 'system.img'):
                    with inner.open(name) as src, (work/name).open('xb') as dst:
                        shutil.copyfileobj(src, dst, 2**20)
        apex = work/'runtime.apex'
        apex.write_bytes(get(work, 'system', '/system/apex/com.android.runtime.apex'))
        with ZipFile(apex) as z:
            (work/'runtime.img').write_bytes(z.read('apex_payload.img'))
        for path in CONFIG:
            data = get(work, 'vendor', path)
            if not data:
                raise ValueError('missing '+path)
            (private/Path(path).name).write_bytes(data)
        props = (private/'build.prop').read_text().splitlines()
        if 'ro.vendor.fingerprint.ta.name=g7.app' not in props or not any(
                x.startswith('ro.vendor.build.fingerprint=google/panther/panther:17/CP3A.261005.002.A1/') for x in props):
            raise ValueError('unexpected vendor build or TA')
        report.update(factory_sha256=FACTORY, g7_sha256=hashlib.sha256((private/'g7.app').read_bytes()).hexdigest())
        print('g7.app', report['g7_sha256'], flush=True)
        files = {}
        for group, todo in [('storage', [*START, 'linker64']), ('goodix', [GOODIX])]:
            while todo:
                name = todo.pop(0)
                if name in files:
                    continue
                source, data = resolve(work, name)
                target = private/name
                target.write_bytes(data)
                result = inspect_elf(target, allow_no_needed=name in ('linker64', 'ld-android.so'))
                files[name] = dict(result, source=source, group=group)
                todo.extend(result['needed'])
        report['elf'] = files
        (out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
        (out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+
                                     f.relative_to(out).as_posix()+'\n' for f in sorted(out.rglob('*')) if f.is_file()))
        out.rename(dest)
        print(len(files), 'ELFs, offline only')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('factory', type=Path)
    parser.add_argument('dest', type=Path)
    args = parser.parse_args()
    collect(args.factory, args.dest)
