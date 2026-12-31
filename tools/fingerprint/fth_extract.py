"""Emit only the two pinned CP2A module inputs as a zip on stdout. Linux, debugfs."""
import hashlib
import io
import os
import subprocess
import sys
from zipfile import ZipFile


def extract(factory, output):
    with ZipFile(factory) as outer, outer.open('panther-cp2a.260705.006/image-panther-cp2a.260705.006.zip') as image:
        with ZipFile(image) as inner:
            if inner.getinfo('vendor_dlkm.img').file_size != 58109952:
                raise ValueError('unexpected vendor_dlkm size')
            data = inner.read('vendor_dlkm.img')
    if hashlib.sha256(data).hexdigest() != '2e8062989bd5c66c5456eba341dd8fc5e5d9eaa8937e5501bcff18914cbbddb9':
        raise ValueError('unexpected vendor_dlkm hash')
    result = io.BytesIO()
    with os.fdopen(os.memfd_create('vendor_dlkm'), 'w+b') as ram, ZipFile(result, 'w') as z:
        ram.write(data)
        ram.flush()
        for name in ('goog_touch_interface.ko', 'fps_touch_handler.ko'):
            module = subprocess.check_output(['debugfs', '-R', 'cat /lib/modules/'+name,
                                              '/proc/self/fd/'+str(ram.fileno())], pass_fds=[ram.fileno()])
            z.writestr(name, module)
    output.write(result.getvalue())


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.stdout.isatty():
        raise SystemExit('usage: python3 fth_extract.py factory.zip > private.zip')
    extract(sys.argv[1], sys.stdout.buffer)
