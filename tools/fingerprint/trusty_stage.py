"""Prepare only the two executables and four missing libraries for linker64 --list."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile

MANIFEST = 'df4c36741aa17415e8ec3c9649ca4ac80d46f2215e3f4e26978bfab5838b5935'
STAGE = ('vendor/bin/storageproxyd', 'vendor/bin/trusty_apploader',
         'vendor/lib64/libhardware_legacy.so', 'vendor/lib64/libtrusty.so',
         'vendor/lib64/server_configurable_flags.so', 'vendor/lib64/android.system.suspend-V1-ndk.so')


def stage(source, dest):
    files = {}
    with ZipFile(source) as z:
        manifest = z.read('SHA256SUMS')
        if sha256(manifest).hexdigest() != MANIFEST:
            raise ValueError('wrong CP2A manifest')
        for line in manifest.decode().splitlines():
            expected, path = line.split()
            data = z.read(path)
            if sha256(data).hexdigest() != expected:
                raise ValueError('wrong input '+path)
            if path in STAGE:
                files[Path(path).name] = data
    if len(files) != len(STAGE):
        raise ValueError('incomplete linker inputs')
    dest.mkdir(mode=0o700)
    for name, data in files.items():
        (dest/name).write_bytes(data)
    (dest/'SHA256SUMS').write_text(''.join(sha256(d).hexdigest()+'  '+n+'\n' for n,d in files.items()))


if __name__ == '__main__':
    stage(*map(Path, sys.argv[1:]))
