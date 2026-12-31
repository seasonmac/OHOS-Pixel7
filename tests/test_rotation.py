from io import BytesIO
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

from tools.graphics.rotation import check
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from rotation_incremental import compare


def evidence():
    lines = ['PID 42']
    for n, rotation in enumerate((0, 1, 2, 3, 0, 0)):
        w, h = (2400, 1080) if rotation % 2 else (1080, 2400)
        if n == 5:
            lines.append('DESKTOP')
        lines += [f'Rotation: {rotation}', f'DisplayRect: [ 0, 0, {w}, {h} ]',
                  f'devprobe0 0 42 7 1 1 0 1 0 [ 0 0 {w} {h} ]', 'Focus window: 7']
    lines.append('DONE')
    prefix = '12-25 12:00:00.000 42 42 I A01200/DevProbe: '
    for api in ['webgl', 'webgl2']:
        lines.append(prefix+f'DevProbeGL {api} PASS 8x64x64 Mali-G710')
    for i in range(1, 6):
        if i <= 4:
            lines.append(prefix+f'requested orientation={i%4+1}')
        lines.append(prefix+f'tap={i}')
        for api in ['webgl', 'webgl2']:
            lines.append(prefix+f'DevProbeGL resume {i} tap {i} {api} PASS')
    return '\n'.join(lines)+'\n'


class RotationTest(unittest.TestCase):
    def test_missing_or_stale_evidence(self):
        text = evidence()
        self.assertEqual(check(text), '42')
        for a, b in [('tap=1', 'tap=2'), ('resume 3', 'resume 1'), ('PASS', 'FAIL'),
                     ('Focus window: 7', 'Focus window: 6'), ('2400, 1080', '1080, 2400'),
                     ('DONE', 'Operation canceled\nDONE'), ('DESKTOP', 'missing')]:
            with self.subTest(token=a), self.assertRaises(ValueError):
                check(text.replace(a, b, 1))

    def test_launcher_change(self):
        def hap(code, manifest=b'original'):
            out = BytesIO()
            with ZipFile(out, 'w') as z:
                z.writestr('module.json', manifest)
                z.writestr('ets/modules.abc', code)
            return out.getvalue()
        marker = b'Cannot read display bounds for gesture'
        new = hap(marker)
        self.assertEqual(compare(hap(b'old'), new), new)
        for bad in (hap(b'missing'), hap(marker, b'changed')):
            with self.assertRaises(ValueError):
                compare(hap(b'old'), bad)
