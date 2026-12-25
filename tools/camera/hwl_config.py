"""Emit only panther CP2A camera data from a verified ext4 image. No library files."""
import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import tarfile

SHA256 = '9ca2076cd5ca39ec6ad2bcb2b2f4d1b2c38e85bf9c949eedcc753bec2441bec1'
PREFIX = 'apex/com.google.pixel.camera.hal'
DIRS = ('etc/camera', 'etc/lib64/camera', 'usr/share')


def include(directory, name):
    return (directory in DIRS and re.fullmatch(r'[a-zA-Z0-9_]+\.(binarypb|tflite)', name)
            and (directory != 'etc/lib64/camera' or name.startswith('panther_')))


def pack(image, stream):
    digest = hashlib.sha256()
    with image.open('rb') as src:
        for chunk in iter(lambda: src.read(1024**2), b''):
            digest.update(chunk)
    if digest.hexdigest() != SHA256:
        raise ValueError('expected CP2A camera image')

    def read(command):
        return subprocess.check_output(['debugfs', '-R', command, str(image)], stderr=subprocess.DEVNULL)

    with tarfile.open(fileobj=stream, mode='w|', format=tarfile.USTAR_FORMAT) as archive:
        for directory in DIRS:
            for line in read('ls -p /' + directory).decode().splitlines():
                if not line:
                    continue
                fields = line.split('/')
                name = fields[5]
                if not include(directory, name):
                    continue
                if fields[2] != '100644':
                    raise ValueError(name)
                data = read('cat /' + directory + '/' + name)
                if len(data) != int(fields[6]) or not data:
                    raise ValueError(name)
                entry = tarfile.TarInfo('/'.join((PREFIX, directory, name)))
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))


if __name__ == '__main__':
    pack(Path(sys.argv[1]), sys.stdout.buffer)
