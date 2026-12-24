import unittest

from tools.video.check_seek_clock import check


def fixture(reset=True):
    lines = ['pid=42', 'focused', 'DEC Normal, H264']
    for n in range(170, 361):
        lines.append(f'scan {round(n*1e6/30)} {n} 100 100 {n}')
    for n in range(61, 361):
        lines.append(f'scan {12200000+round((n-61)*1e6/30)} {n} 100 100 {n+360}')
    lines.extend(['focused', 'DEC Normal, H264'])
    events = ['LocalIJK state=2', 'LocalIJK tick=12000 end=12000 ms=11920',
              'LocalIJK seek=2000', 'IjkPlayer onSeekComplete']
    base = 0 if reset else 12000000
    for i in range(1,31):
        us = 400000*i
        events.append(f'IJKClock: map end={2000000+us} us={base+us} now={12100000+us}')
        if i % 2 == 0:
            now = 12200000+us
            events.append(f'IJKClock: sink pos={(base+us)*48//1000} ns={now*1000} hz=48000 '
                          f'now={now} written={base+us+100000} latency=100000')
    lines.extend('date time 42 88 I '+event for event in events)
    return '\n'.join(lines+['DONE',''])


class SeekClockTest(unittest.TestCase):
    def test_both_counter_behaviors(self):
        for reset in (True, False):
            row = check(fixture(reset))
            self.assertEqual(row['reset'], reset)
            self.assertEqual(row['early_p95_ms'], 0)
            self.assertEqual(row['later_p95_ms'], 0)
            self.assertEqual(row['first_ms'], 200)

    def test_old_callback_between_request_and_completion(self):
        data = fixture().replace('date time 42 88 I IjkPlayer',
            'date time 42 88 I IJKClock: map end=12000000 us=12000000 now=12000000\n'
            'date time 42 88 I IjkPlayer')
        self.assertEqual(check(data)['early_p95_ms'], 0)

    def test_unstable_initial_clock(self):
        data = fixture().replace('pos=38400 ', 'pos=37824 ').replace(
            'latency=100000', 'latency=112000', 1)
        with self.assertRaisesRegex(ValueError, 'unstable output clock'):
            check(data)

    def test_reject_inconsistent_timelines(self):
        for src, dst in [('onSeekComplete','missing'), ('map end=2400000','map end=2500000'),
                         ('latency=100000','latency=10000'), ('hz=48000','hz=44100'),
                         ('scan 12200000 61 ', 'scan 12200000 8 '), ('DONE','')]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                check(fixture().replace(src,dst))
