"""Collect CP2A storage and apploader dependencies offline, without running them."""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

IMAGES = {
    'vendor': 'a5b021eca7a0fed4be4ca8fe6493b04335cce8fe4e0df411b93b03f82dd732bd',
    'system': 'deae982a526497dc55b95dd2084eca36217243d3ae2b810e8537b49f5bca3da6',
}
ROOTS = {
    '/bin/storageproxyd': 'aa0957ab87259faee867af327fc17eb1ad21c7fa7d16850b29e15cdd9efaf3f5',
    '/bin/trusty_apploader': 'd01fee9a05bb75cab194c7c18555e0c28f396ea320c62b0762adce1365cddaab',
    '/firmware/g7.app': '28020a62c5c5bb8e6ac3bdabb37fd99180fb4e2384a1985efdb051ab8039486e',
    '/etc/init/hw/init.gs201.rc': 'b9a56cd3cbc43f610210c0be5bcb32f8e2515df40be8bf6b6df0ad788f1d990e',
    '/etc/init/fingerprint-goodix.rc': 'fa392d1d94f44f028bef1c4eb10698b2b6219f49c137eecff9a327f04438dcc7',
    '/build.prop': '9fe2e74aa2a3ab6e2c909dded1232aabd2852e8f55d3ea6b1629f1c73d02fbc9',
}


def fetch(tmp, image, path):
    return subprocess.check_output(['debugfs', '-R', 'cat '+path, tmp/(image+'.img')], stderr=subprocess.DEVNULL)


def resolve(tmp, name):
    if name in ROOTS:
        data = fetch(tmp, 'vendor', name)
        if hashlib.sha256(data).hexdigest() != ROOTS[name]:
            raise ValueError('mismatched '+name)
        return 'vendor'+name, data
    if not re.fullmatch(r'[a-zA-Z0-9_+.@-]+', name):
        raise ValueError('invalid library name')
    for image, folder in [('vendor', '/lib64/'), ('system', '/system/lib64/'),
                          ('runtime', '/lib64/bionic/'), ('runtime', '/bin/')]:
        data = fetch(tmp, image, folder+name)
        if data.startswith(b'\x7fELF'):
            return image+folder+name, data
    raise ValueError('missing '+name)


def collect(factory, output):
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        with ZipFile(factory) as z, z.open('panther-cp2a.260705.006/image-panther-cp2a.260705.006.zip') as nested, \
                ZipFile(nested) as inner:
            info = inner.read('android-info.txt')
            if b'require version-bootloader=cloudripper-17.0-15199429' not in info.splitlines():
                raise ValueError('unexpected bootloader baseline')
            for image, expected in IMAGES.items():
                path = tmp/(image+'.img')
                with inner.open(path.name) as src, path.open('xb') as dst:
                    shutil.copyfileobj(src, dst, 2**20)
                with path.open('rb') as f:
                    if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
                        raise ValueError('unexpected '+image)
        apex = tmp/'runtime.apex'
        apex.write_bytes(fetch(tmp, 'system', '/system/apex/com.android.runtime.apex'))
        with ZipFile(apex) as z:
            (tmp/'runtime.img').write_bytes(z.read('apex_payload.img'))
        pending = [*ROOTS, 'linker64']
        seen = set()
        blobs = {'android-info.txt': info}
        while pending:
            name = pending.pop(0)
            if name in seen:
                continue
            seen.add(name)
            path, data = resolve(tmp, name)
            blobs[path] = data
            if name == '/firmware/g7.app' or not data.startswith(b'\x7fELF'):
                continue
            if data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00':
                raise ValueError('invalid ARM64 ELF '+path)
            elf = tmp/'elf'
            elf.write_bytes(data)
            dynamic = subprocess.check_output(['readelf', '-d', elf], text=True)
            pending.extend(re.findall(r'\(NEEDED\).*?\[([^]]+)\]', dynamic))
        with ZipFile(output, 'w') as z:
            for path, data in blobs.items():
                z.writestr(path, data)
            z.writestr('SHA256SUMS', ''.join(hashlib.sha256(data).hexdigest()+'  '+path+'\n'
                                            for path, data in blobs.items()))


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.stdout.isatty():
        raise SystemExit('usage: python3 trusty_inputs.py CP2A.zip > private.zip')
    collect(Path(sys.argv[1]), sys.stdout.buffer)
