"""Limit INVALID_FENCE symbol interposition to the owning graphics DSO on lwis01."""
from pathlib import Path
import sys

from capture_incremental import assemble
from lwis_incremental import SNAP, MODULES
from optical_incremental import replacement

LWIS = dict(SNAP, **{
    'super.img': '39defbf781320c031893915b9c09394771e904c0b280e5f578072cb682a7cf3c',
    'vendor.img': 'e3861862f2fdfba35e915990be859f0d8004b52292fbd44d6bfe4628cb02b25b',
})
LIBS = {
    'ndk/libsync_fence.z.so': (
        '8a3b27913853b5c435b3840976e8cf550d68b701360be4023cd1d5409b9af93f',
        'ee5b5852cbf48a421a05975f9aff403e3aa1a4b4450ec63e99414e4bcfc3d29a'),
    'chipset-sdk-sp/libsurface.z.so': (
        'fba45b19926186e16ac8437f5f72db8d5dd1268734fe48007cf1973175c40dda',
        'edf40c1cf8d77d03cb867f55e8faa2e2a90ab99c967966d2ab6953cddbbdba8d'),
}


def build(current, lp, artifacts, binaries, dest):
    changes = [('/system/lib64/'+path, replacement(binaries/Path(path).name, *hashes), 'system_lib_file')
               for path, hashes in LIBS.items()]
    assemble(current, lp, artifacts, dest, LWIS, changes, 'fence.json', extra_modules=MODULES)


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
