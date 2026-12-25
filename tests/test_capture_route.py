"""Build the actual route implementation against fault-injecting ALSA controls."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


class CaptureRouteTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'needs C compiler')
    def test_ownership_close_and_failed_readback(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as tmp:
            exe = Path(tmp)/'route-test'
            subprocess.run(['cc','-std=c11','-pthread','-Wall','-Wextra','-Werror',
                            '-Iports/phone/audio/capture','tests/fixtures/capture_route.c',
                            '-o',str(exe)], cwd=root, check=True)
            self.assertEqual(subprocess.check_output([exe], text=True, timeout=5),
                             'MIC_ROUTE_OK\n')
