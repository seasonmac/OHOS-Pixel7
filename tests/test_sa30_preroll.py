import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class Sa30PrerollTest(unittest.TestCase):
    def test_pause_before_first_pts_and_paused_seek(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / "clock"
            subprocess.run([
                "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                "-Iports/phone/service", "tools/sa30/preroll.cpp", "-o", binary,
            ], cwd=ROOT, check=True)
            result = subprocess.check_output([binary], text=True)
            self.assertEqual(result.splitlines(),
                             ["seek=0 extra_us=0", "seek=1 extra_us=0"])
