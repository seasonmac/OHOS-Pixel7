import unittest

from tools.video.check_ijk import check


def capture(fixed):
    n = 800 if fixed else 0
    size = '1920x1080' if fixed else '2400x1350'
    rows = ['pid=45']
    for i in (0, 1, 2):
        rows += [f'Rotation: {min(i, 1)}', 'DEC Normal, H264 Encoded Stream',
                 f'356: {50*i} 0 0 0 0 0 0 0 domain.MFC-0']
        if i:
            rows += ['DisplayRect: [ 0, 0, 2400, 1080 ]', f'edges={n},{n},{n},{n} bars={n} n=800']
    logs = ['GPU=Mali-G710', 'decoder=OMX.Exynos.AVC.Decoder SetSurface=0', 'acquired 1920x1080',
            'OES swap=1 1080x608 DMA-BUF', 'SurfaceImage=1 XComponent=2']
    logs.extend(f'OES swap={i} {size} DMA-BUF' for i in (241, 361, 481))
    logs.extend(f'LocalIJK position={1000*i} total=24000' for i in range(1, 17))
    rows.extend('date time 45 46 I tag: ' + s for s in logs)
    return '\n'.join(rows+['DONE'])


class IjkTest(unittest.TestCase):
    def test_control_and_fit(self):
        for fixed in (False, True):
            log = capture(fixed)
            check(log, fixed)
            with self.assertRaises(ValueError):
                check(log, not fixed)

    def test_invalid(self):
        for old, new in [('800,800', '0,800'), ('bars=800', 'bars=0'), ('XComponent=2', 'XComponent=1'),
                         ('position=13000', 'position=12000'), ('SetSurface=0', 'SetSurface=1'),
                         ('swap=481', 'swap=480'), ('Rotation: 1', 'Rotation: 0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(capture(True).replace(old, new), True)

    def test_landscape_snapshot(self):
        from tools.video.check_snapshot import edges
        frame = bytearray(2400 * 1080 * 3)
        for y in range(1080):
            start = (2400 * y + 240) * 3
            frame[start:start+5760] = b'\xff' * 5760
        self.assertEqual(edges(frame), [800]*5)
        for wrong in (frame[:-1], frame[660*3:] + frame[:660*3], b'\xff'*len(frame)):
            with self.assertRaises(ValueError):
                edges(wrong)
