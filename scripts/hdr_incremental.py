"""Stage just the verified Surface and Vulkan pair on linear01, without flashing."""
import argparse
from pathlib import Path

from capture_incremental import assemble
from hevc_incremental import BUS
from nfc_incremental import CAMERA, COMBINED, MODULES
from optical_incremental import replacement
from rs_incremental import require_hash

LINEAR = dict(BUS, **{
    'super.img': 'f7c097317784f2a6dc7d2aec0d1f989463c26df69b53c9b88c4711b8419634ee',
    'system.img': 'ffbeaf24f62cd5e2d64a984ce10f04d229a2a8716fbf4449f6d717392b67f78b',
    'vendor.img': '617b946c799f26ef3637559888b2c98875ee073d3be07b52ac39c53b8d8b243d',
})
LIBS = {
    'chipset-sdk-sp/libsurface.z.so': (
        'edf40c1cf8d77d03cb867f55e8faa2e2a90ab99c967966d2ab6953cddbbdba8d',
        'efc7d7fc22026e4de449e9aed024db11e903806cac6e608a8514b6a0be33793a'),
    'libvulkan_swapchain.so': (
        '793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc',
        'ff7a3a594958d3ed722607e10e097bfcb96ac4737ee20e5ffdd36ae79c8d2d44'),
}


def build(current, lp, artifacts, binaries, dest):
    changes = []
    for path, (before, after) in LIBS.items():
        file = binaries / Path(path).name
        require_hash(file, after)
        changes.append(('/system/lib64/' + path, replacement(file, before, after), 'system_lib_file'))
    drivers = {**CAMERA, **{name: MODULES[name] for name in COMBINED}}
    assemble(current, lp, artifacts, dest, LINEAR, changes, 'hdr.json', extra_modules=drivers)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('current', 'lp', 'artifacts', 'binaries', 'dest'):
        parser.add_argument(key, type=Path)
    build(**vars(parser.parse_args()))
