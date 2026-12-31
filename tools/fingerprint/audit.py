"""Offline Pixel 7 fingerprint inventory. Never load the inspected shared objects."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

SERVICE = 'fingerprint_auth_interface_service'
SAMPLE = 'ccacbd08a436d2c0e295b26df29d94e196295fcd32bb8928df3b7517ade1a273'
SDK = Path(os.environ.get('OHOS_NATIVE_HOME', Path.home() / 'Library/OpenHarmony/Sdk/23/native'))


def registered(text):
    """Only the service table indicates a published service. Ignore device declarations."""
    _, marker, block = text.partition('hdf service information in user space, format:')
    total = re.search(r'^total (\d+) services in user space\s*$', block, re.M)
    if not marker or not total:
        raise ValueError('missing user space services')
    names = re.findall(r'^\s*(\S+)\s+:0x[0-9a-f]+\s+:0x[0-9a-f]+\s*$', block[:total.start()], re.M | re.I)
    if len(names) != int(total[1]) or len(set(names)) != len(names):
        raise ValueError('incomplete service table')
    return SERVICE in names


def inspect_elf(path, *, allow_no_needed=False):
    data = path.read_bytes()
    if data[:6] != b'\x7fELF\x02\x01' or data[18:20] != b'\xb7\x00':
        raise ValueError(f'expected aarch64 ELF64: {path.name}')
    dynamic = subprocess.check_output([SDK/'llvm/bin/llvm-readelf', '--dynamic', path], text=True)
    if '(NEEDED)' not in dynamic and not allow_no_needed:
        raise ValueError('no dynamic dependencies')
    return {
        'sha256': hashlib.sha256(data).hexdigest(),
        'needed': sorted(re.findall(r'\(NEEDED\).*?\[([^]]+)\]', dynamic)),
        'references': [s for s in ('/dev/goodix_fp', '/dev/fth_fd', '/dev/trusty-ipc-dev0',
                                   'persist.vendor.udfps.fps_touch_handler_supported',
                                   'ro.vendor.trusty.storage.fs_ready', 'local_hbm_mode',
                                   'interface mock start', 'FingerprintAuthInterfaceImplGetInstance')
                       if s.encode() in data],
    }


def vendor_files(root):
    """Report only files in a locally extracted Android vendor tree, not device user data."""
    if not (root/'etc').is_dir() or not (root/'lib64').is_dir():
        raise ValueError('expected unpacked vendor root')
    files = {}
    for folder in ('etc/init', 'etc/vintf', 'bin', 'lib64', 'apex', 'firmware'):
        base = root/folder
        if not base.resolve().is_relative_to(root.resolve()):
            continue
        for path in sorted(base.rglob('*')):
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                continue
            rel = path.relative_to(root).as_posix()
            if rel not in ('firmware/g7.app', 'lib64/libgf_hal.so', 'lib64/fp_utils.so',
                           'lib64/biometricsuez.so', 'bin/trusty_apploader', 'bin/storageproxyd') and not re.search(
                    'goodix|udfps|fingerprint|libtrusty', rel, re.I):
                continue
            with path.open('rb') as f:
                magic = f.read(6)
            if rel == 'firmware/g7.app':
                files[rel] = {'inspected': False, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            else:
                files[rel] = inspect_elf(path) if magic == b'\x7fELF\x02\x01' else {'inspected': False}
    return files


def audit(dump, service, vendor=None):
    published = registered(dump.read_text())
    lib = inspect_elf(service)
    if 'FingerprintAuthInterfaceImplGetInstance' not in lib['references']:
        raise ValueError('missing fingerprint factory')
    sample = lib['sha256'] == SAMPLE or 'interface mock start' in lib['references']
    return {'published': published, 'sample_detected': sample, 'service_library': lib,
            'android_vendor': None if vendor is None else vendor_files(vendor),
            'status': 'blocked' if sample or not published else 'requires_device_validation'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hdf_dump', type=Path)
    parser.add_argument('service_library', type=Path)
    parser.add_argument('--vendor', type=Path, help='extracted stock Android vendor root')
    args = parser.parse_args()
    result = audit(args.hdf_dump, args.service_library, args.vendor)
    print(json.dumps(result, indent=2))
    raise SystemExit(2 if result['status'] == 'blocked' else 0)
