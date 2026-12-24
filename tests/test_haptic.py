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
