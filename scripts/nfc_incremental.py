"""Stage verified peripheral drivers after boot on fence01."""
from pathlib import Path
import argparse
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
COMBINED = ('goodixfp.ko', 'bcm47765.ko', NFC)


def build(current, lp, artifacts, factory, dest, *, combined=False):
    names = COMBINED if combined else (NFC,)
    extra = {name: MODULES[name] for name in names}
    with tempfile.TemporaryDirectory() as work:
        modules = Path(work)/'modules'
        check(factory, current/'init_boot.img', artifacts/'Module.symvers', modules)
        changes = [(CONFIG, lambda old: configure(old, names), 'vendor_etc_file')]
        for name in names:
            changes.append(('/vendor/modules/'+name, lambda _, n=name: (modules/n).read_bytes(), 'vendor_file'))
        assemble(current, lp, artifacts, dest, FENCE, changes, 'peripherals.json' if combined else 'nfc.json',
                 extra_modules={**CAMERA, **extra})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('current', 'lp', 'artifacts', 'factory', 'dest'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--combined', action='store_true', help='include Goodix and Broadcom before ST21NFC')
    build(**vars(parser.parse_args()))
