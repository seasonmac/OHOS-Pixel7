"""Read-only verification of the reviewed gnss01 location hook path."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess

IMAGES = {
    'system.img': '3b5a2ed7b262564ac59dd4ef839763744fa884852df81ed54c1698ddaf23e8f1',
    'vendor.img': '859292c4988c5f76e346be1a37254d590245367897591e3147e6a3d142d12598',
}
COMMON = '/system/lib64/platformsdk/liblbsservice_common.z.so'
GNSS = '/system/lib64/liblbsservice_gnss.z.so'
LOCATOR = '/system/lib64/liblbsservice_locator.z.so'
MANAGER = '/system/lib64/chipset-sdk-sp/libbegetutil.z.so'
LIBS = {
    COMMON: '5214638d7689737bea421f3625b4796dd97d8254f52ff00768e2a2d891ee849a',
    GNSS: '9511eb00aec0d67dc9b216bc6131db7d0f883fe98761a87904b814fb423ec3a0',
    LOCATOR: '4c60fd2561c4381d37c23bb15bc301775592859988fe1f0dceeef62569d3f8da',
    MANAGER: 'd22bd9210eaaf3805d7c0e3cd9fc86ff540518b8e2c51e1f360171ff656b2cdb',
}
TAGS = (b'Location9HookUtils12RegisterHook', b'GetLocationExtHookMgr',
        b'locationHookMgr', b'LocationProcessStage', b'HookMgrAdd')


def scan(stream, chunk=8 << 20):
    """Count raw symbol occurrences even across read boundaries."""
    digest, tail = sha256(), b''
    counts = {tag: 0 for tag in TAGS}
    while data := stream.read(chunk):
        digest.update(data)
        block = tail + data
        for tag in TAGS:
            counts[tag] += block.count(tag, max(0, len(tail) - len(tag) + 1))
        tail = block[-max(map(len, TAGS)):]
    return digest.hexdigest(), counts


def check(name, digest, counts):
    expected = (1, 1, 1, 5, 18) if name == 'system.img' else (0,) * len(TAGS)
    if counts != dict(zip(TAGS, expected)):
        raise ValueError(f'{name}: hook symbol counts changed, review registrations')
    if IMAGES[name] != digest:
        raise ValueError(f'{name}: image changed, repeat static review')


def audit(root):
    debugfs = os.getenv('DEBUGFS') or shutil.which('debugfs') or '/usr/local/opt/e2fsprogs/sbin/debugfs'
    for name in IMAGES:
        with (root/name).open('rb') as stream:
            digest, counts = scan(stream)
        check(name, digest, counts)
        print(name, digest, *(f'{tag.decode()}={n}' for tag, n in counts.items()))
    for lib, digest in LIBS.items():
        data = subprocess.run([debugfs, '-R', 'cat ' + lib, root/'system.img'],
                              check=True, capture_output=True).stdout
        if sha256(data).hexdigest() != digest:
            raise ValueError(f'{lib}: absent or unreviewed library')
        if lib == COMMON:
            if not all(data.count(tag) == 1 for tag in TAGS[:3]):
                raise ValueError('registration symbols not confined to common library')
        if lib in (GNSS, LOCATOR) and b'Location9HookUtils11ExecuteHook' not in data:
            raise ValueError('unexpected hook invocation ABI')
        print(lib, digest)
    print('stage=15 static_registration=not_found runtime=unchecked')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, nargs='?', default=Path('out/trio2/gnss01'))
    audit(parser.parse_args().root)
