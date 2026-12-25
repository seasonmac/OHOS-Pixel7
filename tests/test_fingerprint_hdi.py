"""Offline integration check with actual HDI-generated headers and image libraries."""
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TRIO = ROOT/'out/trio2'
SDK = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))
TOOLS = SDK/'llvm/bin'


class HdiPropertyProbe(unittest.TestCase):
    def test_real_system_proxy_and_executor_abi(self):
        inputs = (
            TOOLS/'clang++',
            Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs')),
            Path(os.getenv('SYSTEM_IMG', ROOT/'out/p2-meta/images/system.img')),
            Path(os.getenv('FP_OHOS_HEADERS', ROOT/'out/p1-preset/live/ohos')),
            Path(os.getenv('FP_HDI_GEN', TRIO/'reference/out/panther/gen/drivers/interface/fingerprint_auth')),
            TRIO/'cp3a-fp/SHA256SUMS',
        )
        for path in inputs:
            if not path.exists():
                self.skipTest(f'needs local build input {path.name}')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'hdi'
            subprocess.run(['bash', 'tools/fingerprint/hdi/build.sh', TRIO, work],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            probe = work/'fp-hdi'

            def inspect(binary, *args):
                return subprocess.check_output([TOOLS/binary, *args, probe], text=True)

            self.assertIn('AArch64', inspect('llvm-readelf', '-h'))
            needed = re.findall(r'Shared library: \[(.*?)\]', inspect('llvm-readelf', '-d'))
            self.assertEqual(set(needed), {'libfingerprint_auth_proxy_2.0.z.so', 'libhdi.z.so',
                                           'libutils.z.so', 'libc++.so', 'libc.so'})
            imports = inspect('llvm-nm', '-DC', '--undefined-only')
            self.assertIn('IServiceManager::Get()', imports)
            self.assertIn('IFingerprintAuthInterface::Get(std::__h::basic_string', imports)
            self.assertNotIn('std::__n1::', imports)
            self.assertNotIn('RegisterService', imports)
            defined = inspect('llvm-nm', '-C', '--defined-only')
            self.assertIn('SensorProperties::GetProperty(std::__h::vector', defined)
            self.assertIn('read_property(OHOS::HDI::FingerprintAuth::V2_0::IAllInOneExecutor&)', defined)
            self.assertIn('panther_read_sensor_info', defined)
            self.assertNotIn('FingerprintAuthInterfaceImplGetInstance', defined)
            # No system-link libraries in the Android child runtime.
            with tarfile.open(work/'storage.tar') as tar:
                items = set(tar.getnames())
                self.assertEqual({n for n in items if not n.endswith('.so')},
                                 {'goodix-display', 'fp-display', 'SHA256SUMS', 'linker64'})
                self.assertIn('libgf_hal.so', items)
                self.assertFalse(items & {'libfingerprint_auth_proxy_2.0.z.so', 'libhdi.z.so', 'libutils.z.so'})
