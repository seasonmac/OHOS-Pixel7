"""Local-only integration checks. No HAL execution or service activation."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HDI = ROOT/'tools/fingerprint/hdi'
TRIO = ROOT/'out/trio2'
SDK = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))


class FingerprintDriver(unittest.TestCase):
    def test_gnss01_driver_inventory(self):
        system = TRIO/'gnss01/system.img'
        vendor = TRIO/'gnss01/vendor.img'
        hc = TRIO/'gnss-hdi/hc-gen'
        for path in (system, vendor, hc, SDK/'llvm/bin/llvm-readelf',
                     Path(os.getenv('DEBUGFS', '/usr/local/opt/e2fsprogs/sbin/debugfs'))):
            if not path.is_file():
                self.skipTest(f'requires local {path.name}')
        args = [sys.executable, HDI/'audit_driver.py', system, vendor, hc]
        result = json.loads(subprocess.check_output(args))
        self.assertEqual(len(result['verified_libraries']), 7)
        self.assertEqual(result['hcb_sha256'], '0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99')
        self.assertEqual(result['cfg_sha256'], '64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814')
        for flag in ('hcs_host', 'hcs_module', 'hcs_service', 'init_host'):
            self.assertIs(result[flag], False)
        # The presence of a system proxy alone must not pass the vendor audit.
        wrong = subprocess.run([*args[:3], system, hc], capture_output=True)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn(b'missing image file', wrong.stderr)

    def test_loader_does_not_link_client_proxy(self):
        if not Path(os.getenv('FP_DRIVER_HEADERS', TRIO/'driver-ref')).exists() or not SDK.exists():
            self.skipTest('requires real OHOS headers and SDK')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'probe'
            subprocess.run(['bash', HDI/'build-driver.sh', work], cwd=ROOT, check=True, capture_output=True)
            elf = work/'fp-driver'
            dynamic = subprocess.check_output([SDK/'llvm/bin/llvm-readelf', '-d', elf], text=True)
            self.assertEqual(re.findall(r'Shared library: \[(.*?)\]', dynamic), ['libc.so'])
            names = subprocess.check_output([SDK/'llvm/bin/llvm-nm', '-D', '--undefined-only', elf], text=True)
            for name in ('dlopen', 'dladdr', 'dlsym'):
                self.assertIn(name, names)
            self.assertNotIn('FingerprintAuthInterfaceImplGetInstance', names)
