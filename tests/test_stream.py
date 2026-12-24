import unittest
from tools.video.check_stream import check


class StreamTest(unittest.TestCase):
    def test_resume(self):
        lines = ['pid=45']
        for color in ['0,202,7', '13,28,249', '239,223,2', '254,48,243', '0,214,239']:
            lines.extend(['bytes='+color+',255', 'edges=800,800,800,800 bars=800 n=800'])
        for i in range(6):
            lines.extend(['DEC Normal, H264 Encoded Stream', f'356: {i*120} 0 0 0 0 0 0 0 1c8d0000.MFC-0'])
        lines.extend('12-25 05:00:11.000 45 46 I x: ' + msg for msg in [
            'OMX.Exynos.AVC.Decoder SetSurface=0', 'LocalIJK state=0', 'LocalIJK state=1',
            'LocalIJK state=2', 'OES swap=601 1920x1080 DMA-BUF', 'LocalIJK position=23800 total=24000',
            'LocalIJK state=4', 'LocalIJK state=4'])
        lines.append('DONE')
        for a,b in [(0,655360),(655360,1310720),(1310720,2106646)]:
            lines.extend([f'request start={a} end={b}',f'closed offset={b}'])
        raw = '\n'.join(lines+['SuspendDevice is called'])
        self.assertEqual(check(raw)[1], 23800)
        for a,b in [('start=655360', 'start=0'),('state=4', 'state=5'), ('254,48,243','239,223,2'),
                    ('swap=601','swap=121'),('23800','25000'),('356: 480','356: 360'),
                    ('45 46 I','44 46 I')]:
            with self.assertRaises(ValueError):
                check(raw.replace(a,b,1))

    def test_offline_timer(self):
        from tools.video.check_offline import check as offline
        rows = ['pid=23'] + [f'356: {n} 0 0 0 0 0 0 0 1c8d0000.MFC-0'
                             for n in (100,200,270,270,270,270)]
        rows.append('sample=6')
        rows.extend('date time 23 23 I JSAPP: LocalIJK '+msg for msg in
                    ('state=0','state=1','state=2','position=5800 total=24000','state=5'))
        ending = ['DONE', 'closed offset=655360', 'SuspendDevice is called']
        self.assertEqual(offline('\n'.join(rows+ending)), 5800)
        with self.assertRaises(ValueError):
            offline('\n'.join(rows + ['date time 23 23 I JSAPP: LocalIJK position=6800'] + ending))
