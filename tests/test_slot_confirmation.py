import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class ConfirmationTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'requires C compiler')
    def test_devinfo_allowlist_and_idempotence(self):
        source = Path(__file__).resolve().parents[1]/'tools/boot/test_confirm.c'
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp)/'test'
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', source, '-o', binary], check=True)
            subprocess.run([binary], check=True)
