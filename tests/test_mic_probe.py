import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools.audio.check_mic import check


def sample():
    lines = ['permission=-1']
    for i in (1,2):
        lines += ['permission=0', f'start={i}',
                  f'done id={i} ms=3000 calls=150 frames=144000 varying=145 peak=256 bad=0']
    return '\n'.join('12-25 08:27:15.958 100 101 I A01200/DevProbe: MIC '+line for line in lines)


class MicTest(unittest.TestCase):
    def test_two_captures(self):
        self.assertEqual([row['frames'] for row in check(sample())], [144000,144000])

    def test_missing_or_invalid(self):
        for old,new in [('permission=0','permission=-1'), ('start=2','start=1'), ('done','cancel'),
                        ('done','error'), ('bad=0','bad=1'), ('varying=145','varying=0'),
                        ('peak=256','peak=0'), ('ms=3000','ms=4000'), ('frames=144000','frames=40'),
                        ('100 101','200 101')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(sample().replace(old,new,1))

    def test_only_temporary_app_requests_mic(self):
        tools = Path(__file__).resolve().parents[1]/'tools'
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)/'app'
            shutil.copytree(tools/'devprobe/app',app)
            main = app/'entry/src/main'
            manifest = main/'module.json5'
            self.assertNotIn('MICROPHONE',manifest.read_text())
            subprocess.run([sys.executable,str(tools/'audio/prepare_mic.py'),str(main)],check=True)
            permissions = json.loads(manifest.read_text())['module']['requestPermissions']
            self.assertEqual([p['name'] for p in permissions], ['ohos.permission.MICROPHONE'])
            self.assertEqual(permissions[0]['usedScene'],dict(abilities=['EntryAbility'],when='inuse'))
            self.assertEqual((main/'ets/pages/Index.ets').read_bytes(),(tools/'audio/Microphone.ets').read_bytes())
