import unittest
from probe_snapshot import check


class SnapshotTest(unittest.TestCase):
    def test_digit_only(self):
        for w in (270, 540):
            base = bytes((16, 38, 56)) * (w * (w*20//9))
            changed = bytearray(base)
            start = (w * (1660*w//1080) + 660*w//1080) * 3
            changed[start:start+30] = bytes([240]) * 30
            self.assertEqual(check(base, changed, w), 10)
            changed[0] = 255
            for bad in (base, changed, bytes(len(base))):
                with self.assertRaises(ValueError):
                    check(base, bad, w)
