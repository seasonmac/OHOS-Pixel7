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


def bias_log():
    rows = []
    for row in log().replace('pattern strips', 'pattern bias').splitlines():
        if 'opt light ' in row:
            prefix, fields = row.split('opt light ')
            phase, _, stamp, raw = fields.split()
            bias = 89.5 if int(phase) in [1, 5, 10, 18] else 0
            rows.append(f'{prefix}opt bias {stamp} {bias} {float(raw)-bias}')
        rows.append(row)
    return '\n'.join(rows)


class BiasTest(unittest.TestCase):
    def test_exclude_reference_and_count_negative(self):
        from tools.power.light_bias import score
        text = bias_log()
        data = score(text)
        self.assertEqual(data['raw_mae'], 11.125)
        self.assertEqual(data['corrected_mae'], 0.062)
        self.assertEqual(data['improved'], 2)
        for i in range(502,507):
            text = text.replace(f'bias {i} 89.5 0.5', f'bias {i} 91 -1')
        text = text.replace('bias 501 89.5 60.5', 'bias 501 91 59')
        self.assertEqual(score(text)['negative'], 1)

    def test_bad_prediction(self):
        from tools.power.light_bias import score
        for src, dst in [('bias 502 ', 'bias 505 '), ('bias 502 ', 'unmatched 502 '),
                         ('bias 502 89.5 0.5','bias 502 88 0.5'),
                         ('bias 502 89.5 0.5','bias 502 88 2')]:
            with self.subTest(dst=dst), self.assertRaises(ValueError):
                score(bias_log().replace(src,dst))


class ColorProbeTest(unittest.TestCase):
    def test_channels_and_last_segment(self):
        from tools.power.rgb import predict
        ramps = [[0,1,2,3,4], [0,10,20,30,40], [0,100,200,300,400]]
        self.assertEqual(predict(ramps, '000000'), 0)
        self.assertEqual(predict(ramps, 'FF8040'), 124)
        self.assertEqual(predict(ramps, 'C00000'), 3)
        self.assertAlmostEqual(predict(ramps, 'FE0000'), 4-1/63)

    def test_mix_metadata_and_level(self):
        from tools.power.light_bias import MIX, score
        text = bias_log().replace('opt bias ', 'opt mix ').replace('pattern bias',
            'pattern mix\ndate time 44 44 I A01200/DevProbe: opt colors #'+',#'.join(MIX))
        self.assertEqual(score(text)['improved'], 2)
        for src, dst in [('FFE8B6','FFFF00'), ('panel=2521','panel=418'),
                         ('opt mix 501','opt mix 502')]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                score(text.replace(src,dst,1))

    def test_replay_against_independent_ramps(self):
        from tools.power.light_bias import MIX
        from tools.power.rgb import PALETTE, compare

        def build(pattern, palette):
            text = log().replace('pattern strips', 'pattern '+pattern+
                '\ndate time 44 44 I A01200/DevProbe: opt colors #'+',#'.join(palette))
            out = []
            for line in text.splitlines():
                if 'opt light ' in line:
                    prefix, data = line.split('opt light ')
                    phase, ms, stamp, _ = data.split()
                    color = palette[int(phase)]
                    amount = sum(bytes.fromhex(color))/10
                    if pattern == 'mix':
                        out.append(f'{prefix}opt mix {stamp} {amount} 1')
                    line = f'{prefix}opt light {phase} {ms} {stamp} {1+amount}'
                out.append(line)
            return '\n'.join(out)

        calibration = build('rgb', PALETTE)
        validation = build('mix', MIX)
        self.assertEqual(compare(calibration, validation)['corrected_mae'], 0)
        with self.assertRaisesRegex(ValueError, 'panel mismatch'):
            compare(calibration, validation.replace('panel=2521','panel=418'))
        with self.assertRaisesRegex(ValueError, 'prediction mismatch'):
            compare(calibration.replace(' 26.5\n',' 27.5\n').replace(' 7.4\n',' 8.4\n'), validation)
