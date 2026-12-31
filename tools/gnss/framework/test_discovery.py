from pathlib import Path
import os
import re
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IMAGE = ROOT/'out/trio2/gnss01/system.img'


class Discovery(unittest.TestCase):
    def test_read_only_surface(self):
        src = (HERE/'discovery.cpp').read_text()
        self.assertEqual(re.findall(r'->(\w+)\(', src),
                         ['ListAllDevice', 'ListAllService', 'IsProxy', 'GetVersion'])
        self.assertLess(src.index('setuid(1021)'), src.index('IDeviceManager::Get()'))
        self.assertLess(src.index('if (listed || !published)'), src.index('IGnssInterface::Get()'))

    def test_binary(self):
        sdk = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
        headers = Path(os.getenv('GNSS_OHOS_HEADERS', ROOT/'out/p1-preset/live/ohos'))
        params = Path(os.getenv('GNSS_PARAMS_HEADERS',
                                ROOT/'out/p2-meta/vendor-src/base/startup/init/interfaces/innerkits/include/syspara'))
        vendor = Path(os.getenv('GNSS_VENDOR_HEADER', ROOT/'out/cp2a/location_vendor_lib.h'))
        if not all(p.exists() for p in (sdk/'llvm/bin/clang++', headers, params/'parameters.h', IMAGE, vendor)):
            self.skipTest('needs panther headers, SDK 23 and gnss01 system image')
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, SYSTEM_IMG=str(IMAGE), GNSS_DISCOVERY_ONLY='1', GNSS_SESSION_TEST='0')
            subprocess.run(['bash', HERE.parent/'hdi/build.sh', tmp], env=env, check=True, cwd=ROOT)
            binary = Path(tmp)/'gnss-discovery'
            self.assertEqual(list(Path(tmp).iterdir()), [binary])
            symbols = subprocess.check_output([sdk/'llvm/bin/llvm-nm', '-D', binary], text=True)
            for name in ('IDeviceManager3GetEv', 'IServiceManager3GetEv', 'IGnssInterface3GetEb',
                         'setuid', 'setgid', 'setgroups', 'GetBoolParameter'):
                self.assertIn(name, symbols)
            self.assertNotRegex(symbols, 'dlopen|StartGnss|EnableGnss|SetParameter|MakeAndRegisterAbility')


if __name__ == '__main__':
    unittest.main()
