import unittest
from tools.video.check_clock import check


def fixture():
    lines = ['boot','pid=38','pcm idle 0','pcm active 100','focused',
             '356: 100 0 0 0 0 0 0 0 MFC-0','DEC Normal, H264']
    for n in range(160,655):
        t = 1000000+round((n-1)*1000000/30)+50000
        lines.append(f'scan {t} {n} 1000 800 {n+500}')
    lines += ['focused','356: 594 0 0 0 0 0 0 0 MFC-0','DEC Normal, H264']
    events = ['LocalIJK state=0','LocalIJK state=1','LocalIJK state=2',
              'OMX.Exynos.AVC.Decoder SetSurface=0','OH_AudioRenderer_Start',
              'OES swap=601 1920x1080 DMA-BUF']
    events.extend(f'LocalIJK tick={n+1000} end={n+1000} ms={n} audio={24000-n} packets={(24000-n)//21} aac=true'
                  for n in range(1000,24001,1000))
    lines.extend('date time 38 39 I x: '+e for e in events+['LocalIJK state=4'])
    return '\n'.join(lines+['DONE',''])


class ClockTest(unittest.TestCase):
    def test_offset(self):
        values, gaps = check(fixture())
        self.assertEqual(len(gaps),494)
        self.assertAlmostEqual(sum(values)/len(values),50,places=3)

    def test_reject(self):
        for src,dst in [('pcm idle 0','pcm idle 3'),('pcm active 100','pcm active 0'),
                        ('OH_AudioRenderer_Start','missing'),('aac=true','aac=false'),
                        ('state=4','state=5'),('packets=1095','packets=1'),
                        (' 160 1000',' -1 1000'),('594 0','180 0'),
                        ('tick=2000','tick=1950'),('swap=601','swap=1')]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                check(fixture().replace(src,dst))


class SinkTest(unittest.TestCase):
    def test_audio_positions(self):
        from tools.video.check_sink import measure
        rows = []
        for n in range(1, 24):
            us = (n + 1) * 1000000
            rows.append(f'date time 38 40 I A01200/IJKClock: sink pos={48000*n} ns={us*1000} '
                        f'hz=48000 now={us} written={1000000*n+50000} latency=50000')
        text = fixture().replace('DONE', '\n'.join(rows) + '\nDONE')
        offsets, progress, gaps = measure(text)
        self.assertEqual(len(offsets), 495)
        self.assertLess(max(abs(x-50) for x in offsets), 0.001)
        for old, new in [('38 40', '39 40'), ('hz=48000', 'hz=44100'),
                         ('latency=50000', 'latency=0'), (rows[9], ''), ('ns=3000000000', 'ns=2000000000')]:
            with self.assertRaises(ValueError):
                measure(text.replace(old, new))
