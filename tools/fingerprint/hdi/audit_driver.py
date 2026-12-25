"""Read-only checks of the Panther OHOS system proxy and vendor driver configuration."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SERVICE = 'fingerprint_auth_interface_service'
HOST = 'fingerprint_auth_host'
MODULE = 'libfingerprint_auth_driver.z.so'
STUB = 'libfingerprint_auth_stub_2.0.z.so'
FACTORY = 'libfingerprint_auth_interface_service_2.0.z.so'
GET = '_ZN4OHOS3HDI15FingerprintAuth4V2_025IFingerprintAuthInterface3GetEb'


def audit(system, vendor, hc, sdk, debugfs):
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)

        def dump(image, remote):
            target = wd/Path(remote).name
            subprocess.run([debugfs, '-R', f'dump {remote} {target.name}', image.resolve()],
                           cwd=wd, check=True, capture_output=True)
            if not target.is_file() or not target.stat().st_size:
                raise ValueError('missing image file: '+remote)
            return target

        def symbols(path, query):
            return subprocess.check_output([sdk/'llvm/bin/llvm-readelf', query, '--wide', path], text=True)

        digests = {}
        for manifest, image in [('system', system), ('vendor', vendor)]:
            for line in (HERE/(manifest+'.sha256')).read_text().splitlines():
                expected, name = line.split()
                if manifest == 'vendor':
                    name = name.removeprefix('/vendor')
                path = dump(image, name)
                actual = sha256(path.read_bytes()).hexdigest()
                if actual != expected:
                    raise ValueError('unverified ELF: '+name)
                digests[path.name] = actual
        for name, symbol in [(MODULE, 'driverDesc'), (STUB, GET),
                             (FACTORY, 'FingerprintAuthInterfaceImplGetInstance'),
                             ('libfingerprint_auth_proxy_2.0.z.so', GET)]:
            rows = symbols(wd/name, '--dyn-syms').splitlines()
            if not any(' GLOBAL ' in row and ' UND ' not in row and
                       row.split()[-1].split('@')[0] == symbol for row in rows):
                raise ValueError(f'missing export {name} {symbol}')
        if f'[{STUB}]' not in symbols(wd/MODULE, '-d'):
            raise ValueError('driver does not link the expected stub')
        hcb = dump(vendor, '/etc/hdfconfig/hdf_default.hcb')
        cfg = dump(vendor, '/etc/init/hdf_devhost.cfg')
        subprocess.run([hc.resolve(), '-d', hcb.name], cwd=wd, check=True, capture_output=True)
        hcs = (wd/'hdf_default.d.hcs').read_text()
        if 'device_info {' not in hcs or 'hostName =' not in hcs:
            raise ValueError('cannot inspect the HDF device table')
        hosts = json.loads(cfg.read_text())['services']
        if not hosts:
            raise ValueError('empty HDF host list')
        return {
            'verified_libraries': sorted(digests),
            'hcb_sha256': sha256(hcb.read_bytes()).hexdigest(),
            'cfg_sha256': sha256(cfg.read_bytes()).hexdigest(),
            'hcs_host': HOST in re.findall(r'hostName\s*=\s*"([^"]+)"', hcs),
            'hcs_module': MODULE in re.findall(r'moduleName\s*=\s*"([^"]+)"', hcs),
            'hcs_service': SERVICE in re.findall(r'serviceName\s*=\s*"([^"]+)"', hcs),
            'init_host': any(s['name'] == HOST for s in hosts),
        }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('system', type=Path)
    parser.add_argument('vendor', type=Path)
    parser.add_argument('hc', type=Path)
    parser.add_argument('--sdk', type=Path, default=os.getenv('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native'))
    parser.add_argument('--debugfs', default=os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'))
    print(json.dumps(audit(**vars(parser.parse_args())), sort_keys=True))
