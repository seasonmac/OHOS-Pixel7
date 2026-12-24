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
