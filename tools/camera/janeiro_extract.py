"""Extract CP2A Janeiro inputs only. Requires Linux debugfs and Python 3.11."""
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

FACTORY = 'ed94a24e693a28f236e87c9e03436871c2dd6b03b4b56c5839598115d0372b0b'
INNER = 'panther-cp2a.260705.006/image-panther-cp2a.260705.006.zip'
FILES = {'vendor_dlkm.img': ['/lib/modules/janeiro.ko', '/lib/modules/gxp.ko'],
         'vendor.img': ['/firmware/google/edgetpu-janeiro.fw'] +
                       [f'/firmware/gxp_fw_core{i}' for i in range(4)]}


def extract(factory):
    with factory.open('rb') as src:
        if hashlib.file_digest(src, 'sha256').hexdigest() != FACTORY:
            raise ValueError('CP2A factory digest mismatch')
    with tempfile.TemporaryDirectory() as tmp, ZipFile(factory) as outer, outer.open(INNER) as image, \
            ZipFile(image) as archive, tarfile.open(mode='w|', fileobj=sys.stdout.buffer) as out:
        for name, items in FILES.items():
            path = Path(tmp) / name
            with archive.open(name) as src, path.open('xb') as dst:
                shutil.copyfileobj(src, dst, 1024*1024)
            for item in items:
                data = subprocess.check_output(['debugfs', '-R', 'cat '+item, str(path)])
                if not data:
                    raise ValueError(item)
                info = tarfile.TarInfo(Path(item).name)
                info.size = len(data)
                out.addfile(info, io.BytesIO(data))
            path.unlink()


if __name__ == '__main__':
    extract(Path(sys.argv[1]))
