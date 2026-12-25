from pathlib import Path
import unittest

from tools.audio.speaker import check


class SpeakerTest(unittest.TestCase):
    def test_cycle(self):
        text = (Path(__file__).parent/'fixtures/speaker.txt').read_text()
        self.assertEqual(check(text)['rate_hz'], 48059.7)
        for old, new in [('R AMP Enable = 1','R AMP Enable = 0'),
                         ('R SPK: On','R SPK: Off'),
                         ('CSPL_ERRORNO = 0','CSPL_ERRORNO = 1'),
                         ('BDLOG_OVER_TEMP_COUNT = 0','BDLOG_OVER_TEMP_COUNT = 1'),
                         ('DSP1 Firmware = Protection','DSP1 Firmware = Other'),
                         ('POWER STATE = 0','POWER STATE = 1'),
                         ('underruns=0','underruns=1'),
                         ('PROGRESS 1','PROGRESS 0'),
                         ('AUDIO 900','AUDIO 901'),
                         ('RENDER_RC 0','RENDER_RC 1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(text.replace(old,new,1))
        before, after = text.split('PHASE stopped')
        with self.assertRaises(ValueError):
            check(before+'PHASE stopped'+after.replace('AMP Enable = 0','AMP Enable = 1'))
