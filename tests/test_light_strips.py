import unittest

from tools.power.strips import measure


def log():
    lines = ['pid=44', 'DeviceBrightness=179', 'Auto Adjust Brightness: OFF',
             'Display Id=0 State=0 Discount=1.000000 Brightness=179'] + ['panel=2521'] * 20
    prefix = 'date time 44 44 I A01200/DevProbe: '
    lines.append(prefix+'load status=0')
    lines.append(prefix+'opt pattern strips')
    for n in range(20):
        value = 90 if n in (1, 5, 10, 18) else 1
        lines.append(prefix+f'opt light {n} 120 {n*100+1} 150')
        for k in range(5):
            lines.append(prefix+f'opt light {n} {1300+k*200} {n*100+2+k} {value}')
    lines.append(prefix+'opt stop 20')
    return '\n'.join(lines)


class LightStrips(unittest.TestCase):
    def test_steady_only(self):
        kind, data = measure(log())
        self.assertEqual(kind, 'strips')
        self.assertEqual(measure(log().replace('pattern strips','pattern mask')), ('mask', data))
        self.assertEqual([i for i,v in enumerate(data) if v > 10], [1,5,10,18])

    def test_reject_incomplete_or_drifting(self):
        for a,b in [('pattern strips','pattern wrong'), ('panel=2521','panel=145'), ('opt stop 20','opt stop 11'),
                    ('light 18 1300','light 18 100'), ('44 44 I','45 44 I'),
                    ('light 12 1300 1202','light 12 1300 1'), (' 1902 1',' 1902 nan')]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                measure(log().replace(a,b,1))
        with self.assertRaises(ValueError):
            measure(log().replace(' 90\n',' 1\n'))
