"""Preserve the observed Pixel 7 system library when producing matched display trials."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace

if __package__:
    from .wake_super import WAKE, LibraryTrial
else:
    from wake_super import WAKE, LibraryTrial
from phone162 import require
from phone_p0 import digest
from rs_incremental import snapshot

PRESERVE = LibraryTrial(
    'gnss01', WAKE.baseline, '/system/lib64/libhapverify.z.so',
    'a73f18c65274f9a4a144bf53e0931fcc3b97a7d5b09be8c5fdb553fd62393247',
    'c5b8fc99206f139c84d05d29777fab02421158ad83c9301f4006f0f476752d0e')
ICU = '/system/usr/ohos_icu/icudt72l.dat'


def check_files(stock, device):
    expected = {p: row[1] for p, row in stock.items() if row[0] == 'file'}
    require(len(expected) == 4558 and expected.get(PRESERVE.path) == PRESERVE.candidate, 'unexpected rollback')
    require(expected.get(ICU) == '9972f926a86e7081502a9c5ff1cc14f6bd8088657dab4d5b59366a64e535f620', 'wrong ICU')
    expected[ICU] = '49ffcff1815988587c276d7daab7c44642f747bd6413592a01e4f679cb76d9de'
    lines = device.read_text().splitlines()
    require(len(lines) == len(expected)+1 and lines[-1] == 'END', 'incomplete device inventory')
    require(set(lines[:-1]) == {f'{sha}  {p}' for p, sha in expected.items()}, 'unmatched device files')


def build(original, lp, preserved, display, inventory, dest):
    require(not dest.exists() and not dest.is_symlink(), 'destination exists')
    with TemporaryDirectory(dir=dest.parent) as tmp:
        pair = Path(tmp)/'pair'
        pair.mkdir()
        rollback = pair/'rollback'
        PRESERVE.build(original, lp, preserved, rollback)
        check_files(snapshot(rollback/'system.img'), inventory)

        hashes = {file.name: digest(file) for file in rollback.glob('*.img')}
        hashes['lp.bin'] = WAKE.baseline['lp.bin']
        trial = replace(WAKE, source='wake-pair/rollback', baseline=hashes)
        trial.build(rollback, lp, display, pair/'candidate')
        pair.rename(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('original', 'lp', 'preserved', 'display', 'inventory', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
