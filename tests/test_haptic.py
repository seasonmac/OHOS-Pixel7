import unittest

from tools.haptic.check import check

GOOD = """state 1.00 0
state 1.12 1
state 1.28 0
I DevProbe: pulse request 160 ms
I DevProbe: pulse accepted
DONE
"""


class HapticTest(unittest.TestCase):
    def test_both_sources_required(self):
        self.assertEqual(check(GOOD), 160)
        for bad in ('state 1.12 1', 'state 1.28 0', 'pulse accepted', 'DONE'):
            with self.assertRaises(ValueError):
                check(GOOD.replace(bad, ''))
        with self.assertRaises(ValueError):
            check(GOOD.replace('1.28', '1.48'))

    def test_cancellation_needs_early_stop(self):
        cancelled = GOOD.replace('160 ms', '800 ms').replace('accepted', 'cancelled')
        self.assertEqual(check(cancelled, cancel=True), 160)
        with self.assertRaises(ValueError):
            check(cancelled.replace('1.28', '1.92'), cancel=True)
        with self.assertRaises(ValueError):
            check(cancelled)
        with self.assertRaises(ValueError):
            check(GOOD, cancel=True)


class PresetTest(unittest.TestCase):
    def test_preset_requests_and_hardware(self):
        from tools.haptic.check import presets
        text = 'state 1.00 0\n'
        for i, (effect, duration) in enumerate([('soft', 5), ('hard', 7), ('sharp', 2)]):
            text += f'state {2+i}.00 1\nstate {2+i}.0{duration} 0\n'
            text += f'DevPreset: {effect} support=true info=true\nDevPreset: {effect} accepted\n'
        text += 'DevPreset: panther_unknown support=false info=false\nDevPreset: finished\nDONE\n'
        self.assertEqual(presets(text), [50, 70, 20])
        for old, new in [('info=true', 'info=false'), ('support=false', 'support=true'),
                         ('accepted', 'failed'), ('3.07', '3.25'), ('4.02 0', '4.02 1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                presets(text.replace(old, new, 1))
