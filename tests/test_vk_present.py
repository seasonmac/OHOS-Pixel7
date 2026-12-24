import unittest
from tools.graphics.present.check import times, frame, stats


class PresentTest(unittest.TestCase):
    def test_segments(self):
        def line(s):
            return 'date time 35 37 I A01200/DevPresent: '+s+'\n'
        text = 'pid=35\n'+line('gpu=Mali-G710 target=1080x2292')+line('swap=1080x2292 format=37 images=4')
        t = 0
        stamps = []
        for block in [8000, 16000, 16000, 8000]:
            t += 99999
            for _ in range(120):
                t += block
                stamps.append(str(t))
        for i in range(0, 480, 12):
            text += line(f'us[{i}]= ' + ' '.join(stamps[i:i+12]))
        text += line('presented=480 period=16623600')
        period, first, groups = times(text)
        self.assertEqual((period, first), (16623600, 107999))
        self.assertEqual(groups, [[8000]*238, [16000]*238])
        self.assertEqual(stats(groups[1])['p95_us'], 16000)
        for bad in [text.replace('us[12]', 'us[0]'), text.replace('pid=35', 'pid=36'),
                    text.replace('107999', '999999'), text.replace('presented=480', 'presented=479')]:
            with self.assertRaises(ValueError):
                times(bad)

    def test_black_or_stale_marker(self):
        data = bytearray(1080*2400*3)
        with self.assertRaises(ValueError):
            frame(data)
        for x, y, rgb in [(270,600,[255,0,0]),(810,600,[0,255,0]),(270,1800,[0,0,255]),
                          (810,1800,[255,255,0]),(540,1200,[255,255,255])]:
            for j in range(y-8,y+8):
                pos = (1080*j+x-8)*3
                data[pos:pos+48] = bytes(rgb)*16
        frame(data)
        data[3*(1080*1200+540)] = 0
        with self.assertRaises(ValueError):
            frame(data)
