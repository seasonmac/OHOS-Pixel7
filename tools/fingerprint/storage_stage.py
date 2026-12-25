"""Verify local CP3A extraction and make a private, flat transfer archive with explicit dependency roots."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

if __package__:
    from .cp3a_inputs import FACTORY, GOODIX, LOADER, TEE, START
else:
    from cp3a_inputs import FACTORY, GOODIX, LOADER, TEE, START


CP3A_MANIFEST = 'f5ba8a8a357c49bc67b2e26bf478a4e2141810cad2df77d82648b343c5aeee55'


def verify(root):
    result = root/'cp3a-fp'
    manifest = (result/'SHA256SUMS').read_bytes()
    if sha256(manifest).hexdigest() != CP3A_MANIFEST:
        raise ValueError('CP3A manifest hash mismatch')
    files = {}
    for line in manifest.decode().splitlines():
        digest, path = line.split()
        if (path in files or not re.fullmatch(r'report\.json|private/[a-zA-Z0-9_+.@-]+', path)
                or (result/path).is_symlink() or not (result/path).resolve().is_relative_to(result.resolve())):
            raise ValueError('invalid manifest path')
        data = (result/path).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError('bad hash '+path)
        files[path] = data
    return files


def select(files, mode):
    report = json.loads(files['report.json'])
    if (report['factory_sha256'], report['bootloader'], report['trusty']) != (FACTORY, LOADER, TEE):
        raise ValueError('wrong CP3A version')
    if report['g7_sha256'] != sha256(files['private/g7.app']).hexdigest():
        raise ValueError('TA mismatch')
    blobs = {}
    roots = (GOODIX, 'linker64') if mode == 'goodix' else (*START, 'linker64')
    if mode == 'display':
        roots = ('libgf_hal.so', 'linker64')
    if mode in ('version', 'init'):
        roots += ('libgf_hal.so',)
    groups = ('storage', 'goodix') if mode in ('goodix', 'version', 'init', 'display') else ('storage',)
    pending = list(roots)
    while pending:
        name = pending.pop()
        if name in blobs:
            continue
        if name not in roots and not re.fullmatch(r'[a-zA-Z0-9_+.@-]+\.so', name):
            raise ValueError('unexpected dependency name')
        item = report['elf'][name]
        data = files['private/'+name]
        if (item['group'] not in groups or sha256(data).hexdigest() != item['sha256']
                or data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00'):
            raise ValueError('bad CP3A ELF '+name)
        pending.extend(item['needed'])
        blobs[name] = data
    if 'libtrusty.so' not in blobs or 'libc.so' not in blobs:
        raise ValueError('missing runtime libraries')
    if mode == 'app':
        blobs['g7.app'] = files['private/g7.app']
    return blobs


def pack(root, work, mode):
    blobs = select(verify(root), mode)
    if mode == 'display':
        for name in ('fp-display', 'goodix-display'):
            blobs[name] = (work/name).read_bytes()
    elif mode == 'goodix':
        blobs['load-private'] = (work/'load-private').read_bytes()
    else:
        blobs['storage-bridge.so'] = (work/'storage-bridge.so').read_bytes()
    if mode == 'version':
        blobs['goodix-version'] = (work/'goodix-version').read_bytes()
    if mode == 'init':
        for name in ('goodix-init', 'absent-binder.so'):
            blobs[name] = (work/name).read_bytes()
    if mode in ('storage', 'app', 'version', 'init'):
        for name in ('session', 'sg.ko'):
            blobs[name] = (work/name).read_bytes()
    blobs['SHA256SUMS'] = ''.join(sha256(data).hexdigest()+'  '+name+'\n'
                                  for name, data in sorted(blobs.items())).encode()
    with tarfile.open(work/'storage.tar', 'x', format=tarfile.USTAR_FORMAT) as archive:
        for name, data in blobs.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o600
            archive.addfile(info, BytesIO(data))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('work', type=Path)
    parser.add_argument('mode', choices=('deps', 'storage', 'app', 'goodix', 'version', 'init', 'display'))
    pack(**vars(parser.parse_args()))
