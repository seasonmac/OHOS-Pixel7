import unittest
from tools.graphics.present.check import times, frame, stats, resume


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
        triple = text.replace('images=4', 'images=3')
        self.assertEqual(times(triple, images=3), (period, first, groups))
        with self.assertRaises(ValueError):
            times(triple)
        ten_bit = text.replace('format=37', 'format=64')
        self.assertEqual(times(ten_bit, 64), (period, first, groups))
        from tools.graphics.present.scan import parse
        scan = ten_bit + line('epoch_us=1000') + 'focused\nVmRSS: 100 kB\n'
        scan += ''.join(f'scan {int(t)+1500} {n} 100 30 {n}\n' for n, t in enumerate(stamps, 1))
        scan += 'DONE\n'
        self.assertEqual(parse(scan, 4, 64)[1:], (100, first, period))
        with self.assertRaises(ValueError):
            parse(scan, 4, 37)
        with self.assertRaises(ValueError):
            times(ten_bit)
        with self.assertRaises(ValueError):
            times(text, 64)
        self.assertEqual((period, first), (16623600, 107999))
        self.assertEqual(groups, [[8000]*238, [16000]*238])
        self.assertEqual(stats(groups[1])['p95_us'], 16000)
        for bad in [text.replace('us[12]', 'us[0]'), text.replace('pid=35', 'pid=36'),
                    text.replace('107999', '999999'), text.replace('presented=480', 'presented=479')]:
            with self.assertRaises(ValueError):
                times(bad)

    def test_resume_requires_same_process_and_new_surface(self):
        start = ['show', 'gpu=Mali-G710 target=1080x2292',
                 'swap=1080x2292 format=37 images=4', 'frame=1', 'frame=121']
        events = start + ['hide', 'released'] + start + ['presented=480 period=16600000']
        log = 'original=35\npid=35\n'
        for i, event in enumerate(events):
            tag = 'DevLife' if event in ('show', 'hide', 'frame=1', 'frame=121') else 'DevPresent'
            log += f'date 12:01:00.{i:03d} 35 37 I A01200/{tag}: {event}\n'
        tail, ms = resume(log)
        self.assertEqual(ms, 3)
        self.assertEqual(tail.count('gpu='), 1)
        for bad in [log.replace('original=35', 'original=37'), log.replace('released', 'failed'),
                    log.replace('hide', 'show'), log.replace('frame=121', 'frame=1')]:
            with self.assertRaises(ValueError):
                resume(bad)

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


class ScanTest(unittest.TestCase):
    def test_join_by_frame_id(self):
        from tools.graphics.present.scan import segments
        returns = [1000000 + n*8000 for n in range(480)]
        rows = [(t+50000,i+1,11000,1000,20+i) for i,t in enumerate(returns)]
        blocks = segments([(0,-1,1,1,1)] + rows,returns)
        self.assertEqual(blocks, [([50000]*80,[8000]*79,79)]*4)
        for bad in [rows[41:], rows[:-1], rows[:100]+rows[99:], rows[:100]+rows[112:],
                    rows[:97]+[(1900000,-1,1,1,118)]+rows[98:]]:
            with self.assertRaises(ValueError):
                segments(bad,returns)
        with self.assertRaises(ValueError):
            segments(rows,[v+51000 for v in returns])


class GrayRampTest(unittest.TestCase):
    def test_wake_requires_actual_power_states(self):
        from tools.graphics.present.check import wake_states
        log = 'Current State: AWAKE  Reason: 34\nCurrent State: SLEEP\nCurrent State: AWAKE\n'
        wake_states(log)
        for bad in [log.replace('SLEEP', 'AWAKE'), log + log, 'SuspendDevice is called']:
            with self.assertRaises(ValueError):
                wake_states(bad)

    def test_swipe_preserves_window_without_launch(self):
        from tools.graphics.present.check import wake_states
        log = ('start ability successfully.\noriginal=17\nCurrent State: AWAKE\n'
               'Current State: SLEEP\nCurrent State: AWAKE\n'
               'swipe_from=2 original_window=182\nNo Error\nswipe_to=182\n')
        wake_states(log, swipe=True)
        for invalid in [log.replace('swipe_to=182', 'swipe_to=183'), log.replace('from=2', 'from=182'),
                        log.replace('No Error', 'failed'), log + 'start ability successfully.\n',
                        log + 'Error Code:10106101\n', log.replace('SLEEP', 'AWAKE')]:
            with self.assertRaises(ValueError):
                wake_states(invalid, swipe=True)

    def test_distinguish_srgb_from_unorm(self):
        from tools.graphics.present.check import gray_ramp
        data = bytearray(1080*2400*3)
        for fmt, wrong, codes in [(37, 43, [5, 26, 64, 128, 191]), (43, 37, [39, 89, 137, 188, 225])]:
            for i, value in enumerate(codes):
                for y in range(872, 888):
                    start = (1080*y + 132 + 200*i)*3
                    data[start:start+48] = bytes([value])*48
            self.assertEqual(gray_ramp(data, fmt), codes)
            with self.assertRaisesRegex(ValueError, 'gray'):
                gray_ramp(data, wrong)
            data[(1080*881+141)*3+2] = 255
            with self.assertRaisesRegex(ValueError, 'gray'):
                gray_ramp(data, fmt)
