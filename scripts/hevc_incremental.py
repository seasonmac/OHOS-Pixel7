"""Stage only the ArkUI-tested FCodec on the existing bus01 image set."""
import argparse
from pathlib import Path

from capture_incremental import assemble
from nfc_incremental import CAMERA, COMBINED, FENCE, MODULES
from optical_incremental import replacement

BUS = dict(FENCE, **{
    'super.img': '840be5f77d5b5e0713a6356b655a00e25723d9c7d76f211c40859581e4b09254',
    'vendor.img': 'a62a815a774fbc28fb4829695996998069201bc84bd03bd5b517ee598fe721fc',
})
LIB = '/system/lib64/libfcodec.z.so'
ORIGINAL = 'bbd61bf5d1e94e34e4ed52cd0487af3458871df4f028db62de207b850f060a6d'
CANDIDATE = '51e30e076379508a4ab2a6b377cacb3de0bbcd4aab9c0661c2cec2006f6b6cb1'


def build(current, lp, artifacts, library, dest):
    drivers = {**CAMERA, **{name: MODULES[name] for name in COMBINED}}
    changes = [(LIB, replacement(library, ORIGINAL, CANDIDATE), 'system_lib_file')]
    assemble(current, lp, artifacts, dest, BUS, changes, 'hevc.json', extra_modules=drivers)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'lp', 'artifacts', 'library', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
