import unittest

from tools.graphics.launcher import intervals, parse, summary


def fixture():
    lines = ['boot', 'activeMode: 1080x2400, refreshRate=90']
    for i in range(1, 7):
        focus = ['EntryView  0  42  2  other', 'Focus window: 2']
        lines.extend([f'ROUND {i} 42 88', *focus, f'BEFORE {i}.00 100 200 90 123 VmRSS:  500 kB', 'No Error'])
        for j in range(-1, 45):
            us = i*1000000+550000+j*16600
            t = f'{us//1000000}.{us%1000000:06d}'
            lines.extend([f'< {t}> TE_INTERRUPT te cnt({100+j})', f'< {t}> DECON_FRAMEDONE', str(us*1000)])
        lines.extend([f'AFTER {i+1}.40 184 284 90 123 VmRSS:  501 kB', *focus])
    return '\n'.join(lines+['DONE', 'RESTORED 90', 'SuspendDevice is called'])


class LauncherTest(unittest.TestCase):
    def test_window_deduplication(self):
        values = [0, 550000, 550000, 1250000, 1300000]
        self.assertEqual(intervals(reversed(values), 0), [700000])
        with self.assertRaises(ValueError):
            intervals([600000, 640000], 0)

    def test_measured_refresh(self):
        row = parse(fixture(), 90)
        self.assertEqual(row['te_hz'], 60.24)
        self.assertEqual(row['dpu']['n'], 252)
        self.assertEqual(row['composer'], row['dpu'])
        self.assertEqual(summary([16600]*18+[24900,33200], 16600),
                         dict(n=20, p95_ms=24.9, max_ms=33.2, long=1, long_pct=5.0))

    def test_reject_bad_run(self):
        for old in ['te cnt(115)', 'No Error', 'RESTORED 90', 'Focus window: 2',
                    '90 123', 'ROUND 3 42 88', 'DECON_FRAMEDONE']:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(fixture().replace(old, 'missing', 1 if old != 'DECON_FRAMEDONE' else -1), 90)
