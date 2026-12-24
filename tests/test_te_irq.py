import unittest

from tools.graphics.irq import analyze


def trace():
    boot = '01234567-0123-0123-0123-0123456789ab\n'
    raw = boot
    for n, hz in enumerate([90, 60, 90]):
        raw += f'BEGIN {hz} 90 1102\n'
        for i in range(3):
            t = 3*n + i
            raw += (f'SAMPLE {t}.00 {60*t} 20 420: {50*t} {10*t} 0 0 0 0 0 0 '
                    'gpp0 3 Edge exynos-crtc-0\n')
        raw += f'END {hz}\n'
    return raw + boot + 'restored 90\n'


class IrqTest(unittest.TestCase):
    def test_counts_all_cpus(self):
        results = analyze(trace())
        self.assertEqual([x['matched'] for x in results], [False, True, False])
        self.assertEqual([x['irq_hz'] for x in results], [60]*3)

    def test_invalid_samples(self):
        for old, new in [('420: 50 10', '420: 0 0'), ('60 20', '60 21'),
                         ('gpp0', 'gpp1'), ('restored 90', 'restored 60'),
                         ('01234567', '98765432'), ('60 20', '90 20')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                analyze(trace().replace(old, new, 1))

    def test_operating_rate_pair(self):
        from tools.graphics.irq import compare
        mode = 'activeMode: 1080x2400, refreshRate='
        control = ('screen\nsdc-s6e3fc3-p10\n' + trace() + mode + '90\n')
        cycle = control.replace('BEGIN 60', mode + '60\nOP 60 at 60\nOP 90 at 60\nBEGIN 60')
        self.assertFalse(compare(control, cycle)['cycle'][2]['matched'])
        for old, new in [('OP 60', 'OP 90'), ('1102', '1103'), ('01234567', '98765432'),
                         ('refreshRate=60', 'refreshRate=90'), ('refreshRate=90', 'refreshRate=60')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                compare(control, cycle.replace(old, new))
