"""Check the exact CP3A post-init sensor ABI without executing Android code."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from tools.fingerprint.storage_stage import verify

ROOT = Path(__file__).resolve().parents[1]
TRIO = ROOT/'out/trio2'
NDK = Path(os.getenv('ANDROID_NDK_HOME', Path.home()/'Library/Android/sdk/ndk/30.0.16248370'))
BIN = NDK/'toolchains/llvm/prebuilt'/os.getenv('NDK_HOST_TAG', 'darwin-x86_64')/'bin'


class SensorState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (TRIO/'cp3a-fp/SHA256SUMS').exists() or not (BIN/'llvm-objdump').exists():
            raise unittest.SkipTest('needs CP3A factory extraction and Android NDK')
        cls.hal = verify(TRIO)['private/libgf_hal.so']

    def test_sensor_abi(self):
        # Address references are specific to the SHA-256-pinned CP3A library.
        # .text virtual addresses and file offsets coincide on this build.
        self.assertEqual(self.hal[0x81478:0x81486], b'\x18V26.02.01.86\0')
        library = TRIO/'cp3a-fp/private/libgf_hal.so'
        def disasm(start, end):
            result = subprocess.check_output([BIN/'llvm-objdump', '-d', '--no-show-raw-insn', '--no-print-imm-hex',
                '--start-address='+hex(start), '--stop-address='+hex(end), library], text=True)
            return re.sub(r'\s+', ' ', result)
        detect = disasm(0x71028, 0x71030)
        self.assertIn('add x1, x19, #56', detect)
        self.assertIn('detectSensorEP14gf_sensor_info', detect)
        store = disasm(0x71200, 0x71208)
        self.assertIn('createSensorEPNS_10HalContextE', store)
        self.assertIn('str x0, [x19, #16]', store)
        create = disasm(0x5caf0, 0x5cb38)
        self.assertIn('ldr w8, [x0, #56]', create)
        self.assertIn('cmp w8, #3', create)
        self.assertIn('CustomizedSensorC1EPNS_10HalContextE', create)
        constructor = disasm(0x725c0, 0x725e4)
        self.assertIn('ldr x8, [x8, #3240]', constructor)
        self.assertIn('add x9, x8, #16', constructor)
        self.assertIn('str x9, [x19]', constructor)
        relocs = subprocess.check_output([BIN/'llvm-readelf', '-rW', library], text=True)
        self.assertRegex(relocs, r'000000000007dca8 .*_ZTVN6goodix16CustomizedSensorE ')
        # Both queried methods are simple loads and RET. No sensor or TA request.
        self.assertEqual(self.hal[0x6e710:0x6e718], bytes.fromhex('00604039c0035fd6'))
        self.assertEqual(self.hal[0x6aae0:0x6aaec], bytes.fromhex('0884019100fddf08c0035fd6'))

    def test_cross_link_init(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['bash', ROOT/'tools/fingerprint/build-goodix-init.sh',
                            TRIO/'cp3a-fp/private', tmp], check=True, capture_output=True)
            imports = subprocess.check_output([BIN/'llvm-nm', '-D', '--undefined-only',
                                               Path(tmp)/'goodix-init'], text=True)
            for name in ('mHalVersion', 'CustomizedSensor', 'isSensorUIReady', 'isRunning'):
                self.assertIn(name, imports)
            for name in ('invokeCommand', 'getTaVersion', 'setSensorUIReady', 'authenticate',
                         'getVersionInfo', 'enroll', 'readImage', 'ioctl', 'dlsym'):
                self.assertNotIn(name, imports)
