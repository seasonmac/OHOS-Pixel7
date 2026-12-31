import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.power.build_wake import SOURCE, PROJECT, PATCH, stage

ROOT = Path(__file__).resolve().parents[1]
REF = Path(os.environ.get('WAKE_SOURCE', ROOT/'out/trio2/wake21/ref'))


class DisplayWake(unittest.TestCase):
    def test_series(self):
        self.assertEqual((ROOT/'patches/series').read_text().splitlines().count(f'{PROJECT} {PATCH}'), 1)

    def test_unknown_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/SOURCE).parent.mkdir(parents=True)
            (path/SOURCE).write_bytes(b'unknown')
            with self.assertRaises(ValueError):
                stage(path, path/'staged', ROOT/'patches'/PATCH)

    @unittest.skipUnless((REF/SOURCE).is_file(), 'provide matching WAKE_SOURCE')
    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            patched = stage(REF, out/'src', ROOT/'patches'/PATCH)
            for src in (REF/SOURCE, patched):
                code = src.read_text()
                start = code.index('bool DisplayPowerController::SetDisplayState(')
                end = code.index('DisplayState DisplayPowerController::GetDisplayState(', start)
                (out/'method.inc').write_text(code[start:end])
                flags = ['-DPATCHED'] if src == patched else []
                subprocess.run(['c++', '-std=c++17', '-pthread', '-Wall', '-Wextra', '-Werror',
                                *flags, '-I', out, ROOT/'tests/test_display_wake.cpp', '-o', out/'test'], check=True)
                subprocess.run([out/'test'], timeout=5, check=True)
