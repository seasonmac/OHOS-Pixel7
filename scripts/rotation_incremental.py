"""Build the Panther rotation candidate from the verified haptic01 image."""
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

from capture_incremental import SHA, assemble, require, require_hash
from haptic_incremental import INPUT

HAPTIC = dict(INPUT, **{
    'super.img': '3ca587313879bce4e50811ca05f8ecbac55b4427adeba2e509ce54ecbad41934',
    'vendor.img': '47259184eca0b5b852f094fccb5c442012ea4334156c4af039c4c5084f32bd4b',
})
LAUNCHER = '/system/app/com.ohos.launcher/Launcher.hap'


def compare(old, new):
    with ZipFile(BytesIO(old)) as a, ZipFile(BytesIO(new)) as b:
        require(len(set(b.namelist())) == len(b.namelist()) and
                sorted(a.namelist()) == sorted(b.namelist()), 'HAP file list')
        require([n for n in a.namelist() if a.read(n) != b.read(n)] == ['ets/modules.abc'],
                'expected code-only change')
        require(b'Cannot read display bounds for gesture' in b.read('ets/modules.abc'),
                'missing gesture fix')
    return new


def build(current, lp, artifacts, hap, dest):
    require_hash(hap, 'd727d048e286609cd663437f428dddc59bc975003917782a9cc6a150d4cdc891')

    def replace(old):
        require(SHA(old).hexdigest() == 'aaedbb675e2a44b7c83ee461f91a484c298a5685f572b8e6d3b204d2a9bf3361',
                'unexpected system Launcher')
        return compare(old, hap.read_bytes())

    assemble(current, lp, artifacts, dest, HAPTIC, [(LAUNCHER, replace, 'system_file')], 'rotation.json')


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
