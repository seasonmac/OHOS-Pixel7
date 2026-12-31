"""Extract only pinned private ARM64 inputs for panther dependency checks."""
import hashlib
from pathlib import Path
import shutil
import runpy
import subprocess
import sys
import tempfile
from zipfile import ZipFile

FACTORY = 'ed94a24e693a28f236e87c9e03436871c2dd6b03b4b56c5839598115d0372b0b'
INNER = 'panther-cp2a.260705.006/image-panther-cp2a.260705.006.zip'


def verify(path, digest):
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
            raise ValueError(f'unexpected input {path.name}')


def extract(archive, name, output):
    with archive.open(name) as src, output.open('xb') as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)


def dump(tmp, image, path, dest):
    subprocess.run(['debugfs', '-R', f'dump {path} {dest}', image+'.img'],
                   cwd=tmp, check=True, capture_output=True)
    if not (tmp/dest).is_file():
        raise ValueError(f'cannot extract {image} {path}')


def extras(tmp, dest):
    dest.mkdir()
    for path, expected in {
        '/etc/gnss/lhd.conf': '4c628dc6e160f8fd2aff4c44275a958cdc405a1f707ede95a6f71ca659ab82ae',
        '/etc/gnss/gps.xml': 'b022931a5093e76a18e7b48e95a979531a801083272210c950f37971378604c4',
        '/firmware/SensorHub.patch': 'ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55',
    }.items():
        name = Path(path).name
        dump(tmp, 'vendor', path, name)
        verify(tmp/name, expected)
        (tmp/name).rename(dest/name)
    radio = Path(__file__).resolve().parents[1]/'gnss/cp2a-radio.sha256'
    for row in radio.read_text().splitlines():
        expected, name = row.split()
        dump(tmp, 'vendor', '/lib64/'+name, name)
        verify(tmp/name, expected)
        (tmp/name).rename(dest/name)
    pack = runpy.run_path(str(Path(__file__).resolve().parents[1]/'camera/hwl_config.py'))['pack']
    with (dest/'hwl-config.tar').open('xb') as stream:
        pack(tmp/'cam.img', stream)
    verify(dest/'hwl-config.tar', 'bd2d8cb07772e39bfbcb34f6ea3b33a30489e8b4935be72177444086f54a589c')


def collect(factory, output, config=None):
    verify(factory, FACTORY)
    output.mkdir()
    with tempfile.TemporaryDirectory(dir=output) as work:
        tmp = Path(work)
        with ZipFile(factory) as outer, outer.open(INNER) as image, ZipFile(image) as archive:
            for name in ['vendor.img', 'system.img']:
                extract(archive, name, tmp/name)
        dump(tmp, 'vendor', '/apex/com.google.pixel.camera.hal.apex', 'cam.apex')
        dump(tmp, 'system', '/system/apex/com.google.android.tethering.apex', 'net.capex')
        with ZipFile(tmp/'net.capex') as net:
            extract(net, 'original_apex', tmp/'net.apex')
        for name in ['cam', 'net']:
            with ZipFile(tmp/(name+'.apex')) as apex:
                extract(apex, 'apex_payload.img', tmp/(name+'.img'))
        if config is not None:
            extras(tmp, config)
        files = {}
        manifest = Path(__file__).with_name('cp2a.sha256')
        for line in manifest.read_text().splitlines():
            digest, image, path = line.split()
            name = Path(path).name
            if name in files:
                raise ValueError(f'duplicate {name}')
            dump(tmp, image, path, name)
            verify(tmp/name, digest)
            (tmp/name).rename(output/name)
            files[name] = digest
        (output/'SHA256SUMS').write_text(''.join(f'{v}  {k}\n' for k,v in files.items()))


if __name__ == '__main__':
    collect(*map(Path, sys.argv[1:]))
