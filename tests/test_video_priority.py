import unittest

from tools.video.priority import panel


class PlaybackCadenceTest(unittest.TestCase):
    def test_overlap_and_te_loss(self):
        samples = [f'SAMPLE {n/4} 202000 0 0 30000' for n in range(36)]
        te = [f'TE {i*16667/1e6:.6f} {i}' for i in range(525)]
        done = [f'DONE_US {i*33334/1e6:.6f}' for i in range(263)]
        raw = '\n'.join(samples+te+done+te+done)
        gaps, rate = panel(raw)
        self.assertAlmostEqual(rate, 60, places=2)
        self.assertEqual(set(gaps), {33334})
        with self.assertRaisesRegex(ValueError, 'TE coverage'):
            panel(raw.replace(te[100]+'\n', ''))
        with self.assertRaisesRegex(ValueError, 'display coverage'):
            panel('\n'.join(samples+te+done[50:]))
        with self.assertRaisesRegex(ValueError, 'samples'):
            panel('\n'.join(samples[1:]+te+done))
