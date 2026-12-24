"""Add the verified ST21NFC bus driver after boot on fence01."""
from pathlib import Path
import sys
import tempfile

from capture_incremental import assemble
from fence_incremental import LWIS
from lwis_incremental import CONFIG, MODULES as CAMERA, configure
from peripheral_check import MODULES, check

FENCE = dict(LWIS, **{
    'super.img': 'b1072d5c9c565c02e8c3e75bad6ab11d150523e2b8fb63737379841524be8493',
    'system.img': '9afdcc42b8d52eccc4161c1d44edac6b35d334bc54685a1a02f11944e6eeb4bb',
})
NFC = 'st21nfc.ko'


def build(current, lp, artifacts, factory, dest):
    with tempfile.TemporaryDirectory() as work:
        modules = Path(work)/'modules'
        check(factory, current/'init_boot.img', artifacts/'Module.symvers', modules)
        changes = [(CONFIG, lambda old: configure(old, [NFC]), 'vendor_etc_file'),
                   ('/vendor/modules/'+NFC, lambda _: (modules/NFC).read_bytes(), 'vendor_file')]
        assemble(current, lp, artifacts, dest, FENCE, changes, 'nfc.json',
                 extra_modules={**CAMERA, NFC: MODULES[NFC]})


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
