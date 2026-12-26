"""Offline cross-check of stock userspace defaults and the installed driver image."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from tools.fingerprint.touch.profile import extract

ROOT = Path(__file__).resolve().parents[1]
TRIO = ROOT/'out/trio2'
MODULE = ROOT/'out/cp2a/fth/fps_touch_handler.ko'
TOOLS = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))/'llvm/bin'


class TouchContract(unittest.TestCase):
    def test_wrong_driver_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'target FTH module'):
            extract(TRIO, b'')

    def test_factory_and_module_contract(self):
        if not (TRIO/'cp3a-fp/SHA256SUMS').exists() or not MODULE.is_file() or not (TOOLS/'clang').is_file():
            self.skipTest('requires CP3A extraction, target FTH module and OHOS SDK')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)/'touch'
            subprocess.run(['bash', 'tools/fingerprint/touch/build-region.sh', TRIO, work, MODULE],
                           check=True, capture_output=True, cwd=ROOT)
            profile = json.loads((work/'profile.json').read_text())
            self.assertEqual(profile['region'], [440, 1613, 640, 1813])
            self.assertEqual(profile['release_region'], [340, 1513, 740, 1913])
            self.assertEqual((profile['version'], profile['version_query'], profile['configure_command']),
                             (7, 109, 117))
            self.assertTrue(profile['handler_default'] and profile['down_up_default'])
            imports = subprocess.check_output([TOOLS/'llvm-nm', '-D', '--undefined-only',
                                               work/'fth-version'], text=True)
            self.assertIn('ioctl', imports)
            self.assertNotRegex(imports, r'\b(read|write|mmap|poll|recv|dlopen|dlsym)\b')
            def instructions(path, start, end):
                text = subprocess.check_output([TOOLS/'llvm-objdump', '-d', '--no-show-raw-insn',
                    '--no-print-imm-hex', '--start-address='+hex(start), '--stop-address='+hex(end), path],
                    text=True)
                return re.sub(r'\s+', ' ', text)
            query = instructions(work/'fth-version', 0, 0xffffffff)
            self.assertEqual(len(re.findall(r'\bbl [^ ]+ <ioctl@plt>', query)), 1)
            self.assertIn('mov w1, #109', query)
            status = instructions(work/'fth-status', 0, 0xffffffff)
            self.assertEqual(profile['status_query'], 116)
            self.assertEqual(len(re.findall(r'\bbl [^ ]+ <ioctl@plt>', status)), 2)
            self.assertIn('mov w1, #109', status)
            self.assertIn('mov w1, #116', status)
            self.assertNotIn('mov w1, #117', status)
            self.assertIn('mov w2, #32', instructions(MODULE, 0x13bc, 0x13c4))
            self.assertIn('ldrb w', instructions(MODULE, 0x1a24, 0x1a28))
            self.assertTrue((work/'libpanther_fth_region.a').is_file())
            subprocess.run(['cc', '-std=c11', '-D_GNU_SOURCE', '-D_DARWIN_C_SOURCE',
                            '-Wall', '-Wextra', '-Werror', '-I', work,
                            *[f'-D{name}=test_{name}' for name in
                              ('fcntl', 'lstat', 'fstat', 'ioctl', 'close')],
                            'tests/test_fingerprint_touch_region.c', '-o', work/'test-region'],
                           check=True, cwd=ROOT)
            subprocess.run([work/'test-region'], check=True)
            private = TRIO/'cp3a-fp/private'
            hal = instructions(private/'libgf_hal.so', 0x74b30, 0x74b74)
            for step in ('sub w12, w9, w8', 'sub w13, w10, w8', 'add w9, w8, w9', 'add w8, w10, w8',
                         'FpsTouchHandler9Configure'):
                self.assertIn(step, hal)
            configure = instructions(private/'fp_utils.so', 0x2f7f8, 0x2f8ac)
            self.assertEqual(configure.count('mul w'), 4)
            self.assertIn('cmp w4, #7', configure)
            self.assertIn('mov w20, #117', configure)
            self.assertIn('cmp w2, #7', instructions(MODULE, 0x1340, 0x134c))
            for step in ('asr w9, w9, #1', 'asr w8, w8, #1', 'sub w9, w12, w9',
                         'sub w10, w14, w8', 'add w13, w11, w9', 'add w8, w11, w8'):
                self.assertIn(step, instructions(MODULE, 0x140c, 0x148c))
