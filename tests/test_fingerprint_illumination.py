"""Offline checks. Never launch the device controller."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'tools/fingerprint/illumination'
SDK = Path(os.getenv('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))


class Illumination(unittest.TestCase):
    def test_policy_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp)/'policy'
            subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', SRC,
                            ROOT/'tests/test_fingerprint_illumination.cpp', '-o', program], check=True)
            subprocess.run([program], check=True, timeout=4)

    def test_separate_read_only_executable(self):
        trio = ROOT/'out/trio2'
        if not (SDK/'llvm/bin/clang++').exists() or not (trio/'cp3a-fp/SHA256SUMS').exists():
            self.skipTest('requires CP3A and OHOS SDK')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'spot'
            subprocess.run(['bash', SRC/'build.sh', trio, out], cwd=ROOT, check=True)
            def imports(name):
                return subprocess.check_output([SDK/'llvm/bin/llvm-nm', '-C', '--undefined-only',
                                                out/name], text=True)
            check = imports('fp-preflight')
            worker = imports('libpanther_lhbm.a')
            for symbol in ('pwrite', 'recv', 'prctl', 'flock'):
                self.assertIn(symbol, worker)
                self.assertNotIn(symbol, check)
            for code in (worker, check):
                for name in ('dlopen', 'getAuthenticatorId', 'Authenticate', 'Enroll', 'SetContextObject'):
                    self.assertNotIn(name, code)
            self.assertFalse((out/'fp-controller').exists())
