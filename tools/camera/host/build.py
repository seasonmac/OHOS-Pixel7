"""Generate uninstalled camera host configuration on the verified gnss01 vendor."""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from tools.gnss.hdi.configure import extend

HOST = dict(name='camera_host', path=['/vendor/bin/hdf_devhost', '-i', '11', '-n', 'camera_host'],
            uid='camera_host', gid=['camera_host', 'uhdf_driver'], secon='u:r:camera_host:s0')
BASE = {
    '/etc/hdfconfig/hdf_default.hcb': '0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99',
    '/etc/init/hdf_devhost.cfg': '64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814',
    '/lib64/libcamera_host_service_1.0.z.so': 'b9987448b91eb4c42969bc588c32adf42b0593479d70b1d06dcf09dd2387166b',
}


def generate(hc, image, dest):
    data = {}
    for path, expected in BASE.items():
        blob = subprocess.check_output([os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'),
                                        '-R', 'cat ' + path, image])
        if sha256(blob).hexdigest() != expected:
            raise ValueError('unexpected camera baseline ' + path)
        data[Path(path).name] = blob
    hcb, cfg = extend(hc, data['hdf_default.hcb'], data['hdf_devhost.cfg'],
                      host=HOST, node='camera', fragment=HERE/'host.hcs')
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        src = 'camera_host_config.hcs'
        (wd/src).write_bytes((HERE/src).read_bytes())
        subprocess.run([hc.resolve(), src], cwd=wd, check=True)
        camera = (wd/'camera_host_config.hcb').read_bytes()
        if camera.count(b'libpanther_camera_vdi.z.so\0') != 1:
            raise ValueError('missing panther camera VDI')
    dest.mkdir(parents=True, exist_ok=False)
    for name, payload in [('hdf_default.hcb', hcb), ('hdf_devhost.cfg', cfg), ('camera_host_config.hcb', camera)]:
        (dest/name).write_bytes(payload)
        print(sha256(payload).hexdigest(), name)


if __name__ == '__main__':
    generate(*map(Path, sys.argv[1:]))
