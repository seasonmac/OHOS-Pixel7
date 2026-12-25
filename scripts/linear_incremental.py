"""Build a bus01 graphics trial with the paired GBM and Vulkan changes only."""
import argparse
from pathlib import Path

from capture_incremental import assemble
from hevc_incremental import BUS
from nfc_incremental import CAMERA, COMBINED, MODULES
from optical_incremental import replacement
from rs_incremental import require_hash

ICD = '/system/lib64/libpanther_icd.so'
ALLOCATOR = '/vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so'
ICD_CONTROL = 'ff3a4ea88b6b2e2fa7a759dc53cf91330ef3fe8c23441a6684bda94ba4f44761'
ICD_TRIAL = 'a25e1d3c79dd19986b4bdd5c13357786ab3a2482f92b94de870bd5af58e40e57'
ALLOC_CONTROL = '89272d5ec77e40efe7787843cdd6677db9abc07004253dce5e1ef65d057db3aa'
ALLOC_TRIAL = '0193c23ebdbf3c972fd0519a0d3fab214232b80377444c8f20af3f3dc8ee2022'


def build(current, lp, artifacts, icd, allocator, dest):
    require_hash(icd, ICD_TRIAL)
    require_hash(allocator, ALLOC_TRIAL)
    changes = [
        (ICD, replacement(icd, ICD_CONTROL, ICD_TRIAL), 'system_lib_file'),
        (ALLOCATOR, replacement(allocator, ALLOC_CONTROL, ALLOC_TRIAL), 'vendor_lib_file'),
    ]
    drivers = {**CAMERA, **{name: MODULES[name] for name in COMBINED}}
    assemble(current, lp, artifacts, dest, BUS, changes, 'linear.json', extra_modules=drivers)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'lp', 'artifacts', 'icd', 'allocator', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
