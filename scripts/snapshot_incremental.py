"""Build the full-display capture candidate from optical02 without device access."""
from pathlib import Path
import sys

from capture_incremental import assemble
from optical_incremental import ROTATION, replacement

OPTICAL = dict(ROTATION, **{
    'super.img': 'ddb460935155872f7ae2b28539efa01cdb571e7fe8ec8774fd1928b49af06ad8',
    'system.img': 'c06b87bd817203cd2d27b8c0a59347ed90e887ecab28f01a00a6a432618d09fa',
    'vendor.img': 'af340ec62253bbfaa6277f02e9f71b392bd369b0efa6a246b8386c6cd46d7cf3',
})


def build(current, lp, artifacts, binaries, dest):
    service = replacement(binaries/'librender_service.z.so',
        'ec0a867637dbb2b9e924eaf7ad229e39fc09178469d6ff5e8a8b47b539764e1b',
        '9ec332279e63d59a25d854e551464a04afe81ae38a307ac10f6f47f02b2127fc')
    assemble(current, lp, artifacts, dest, OPTICAL,
             [('/system/lib64/librender_service.z.so', service, 'system_lib_file')],
             'snapshot.json')


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
