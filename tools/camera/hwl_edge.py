"""Linux build host. Stream the CP2A camera's optional Edge TPU runtime to stdout."""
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
FILES = {
    'libgxp.so': '00e335f4cc61f13f838c96a45f22809d534d32f5b4e99662a0914c4fd34acf1a',
    'gxp_metrics_logger.so': '3279124e95f868b4740bc397e71036e70058bfe8f0c30605b6b6aad526c0c9c3',
    'libGLESv1_CM.so': '89897122437e41d2780291850c5d104e3bb91c298f656734e4b28ad06207390c',
    'lib_aion_buffer.so': '5446e9e21dad259ab7e1e2434931536bc6660053dcd19d129ae421baf4fa14ef',
    'libmetrics_logger.so': 'cceefce8e467dedbab3571fdf26dc4641517a2a49bddd61d89473ac6d42ad71d',
    'com.google.edgetpu.tachyon-ndk.so': '758cb275b864904034deb56b121cf65da159bc8ce5054c06bb610ee2c27a2e56',
    'com.google.edgetpu_app_service-V3-ndk.so': '04e9fed85b24b7326b748ff601138780d482f162abd1fe00ff6251789c6957ae',
    'com.google.edgetpu_vendor_service-V2-ndk.so': '04ff000a6c063661658f497ed1f40d3258fa203f3ce33301bd5eb9b18e478680',
    'libedgetpu_client.google.so': 'a7fe6b85923ec0a0ee7d44c373b7ad56dbcdc30a4484e9a28489ae0f5ce19359',
    'libedgetpu_tachyon.google.so': '9fceda5c51e9ed5a144ccbb4c78ccb75cba561723486ab65b203748455106874',
    'libedgetpu_util.so': '90908694f78f8b876f92a48ba5a621f6606b1779566a6880242b130afc5af245',
}


def pack(read, stream):
    with tarfile.open(mode='w|', fileobj=stream, format=tarfile.USTAR_FORMAT) as archive:
        for name, digest in FILES.items():
            data = read(name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(name)
            info = tarfile.TarInfo('vendor/panther/' + name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def extract(factory):
    with factory.open('rb') as src:
        if hashlib.file_digest(src, 'sha256').hexdigest() != FACTORY:
            raise ValueError('CP2A factory digest mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        data = {}
        with ZipFile(factory) as outer, outer.open(INNER) as image, ZipFile(image) as archive:
            for partition in ('vendor.img', 'system.img'):
                path = Path(tmp)/partition
                with archive.open(partition) as src, path.open('xb') as dst:
                    shutil.copyfileobj(src, dst, 1024*1024)
                for name in FILES:
                    system = name == 'libGLESv1_CM.so'
                    if system != (partition == 'system.img'):
                        continue
                    libdir = '/system/lib64/' if system else '/lib64/'
                    data[name] = subprocess.check_output(['debugfs', '-R', 'cat '+libdir+name, str(path)])
                path.unlink()
        pack(data.__getitem__, sys.stdout.buffer)


if __name__ == '__main__':
    extract(Path(sys.argv[1]))
