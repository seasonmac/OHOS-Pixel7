import unittest
from tools.video.check import COLORS, phase, validate


class PlaybackTest(unittest.TestCase):
    def test_phase(self):
        for n, color in enumerate(COLORS):
            self.assertEqual(phase(bytes(color)), n)
        for pixel in [bytes(3), bytes([127]*3), b'']:
            with self.assertRaises(ValueError):
                phase(pixel)

    def test_cycle(self):
        log = 'capture=7 keep=false DevVideo: paused keep=true DevVideo: started DevVideo: position=3'
        rows = [(i*4, i*120, 100, i*4 % 24, i % 6) for i in range(7)]
        validate(rows, log)
        for broken in [rows[:-1], rows[:5]+rows[4:6], [(t,i,r,p,0) for t,i,r,p,_ in rows],
                       [(t,i//2,r,p,c) for t,i,r,p,c in rows]]:
            with self.assertRaises(ValueError):
                validate(broken, log)
        for key in ('paused', 'started', 'keep=false', 'keep=true'):
            with self.assertRaises(ValueError):
                validate(rows, log.replace(key, 'missing'))
