from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.video.check_wake import STEPS, verify


def fixture():
    boot = '6ad134d8-0000-0000-0000-000000000000\n'
    log = boot
    for n in range(1, 6):
        for i, step in enumerate(STEPS):
            lock = i in (1, 2, 3)
            state = 'SLEEP' if i in (1, 2) else 'AWAKE'
            clock = n*20 + [0, 3, 4, 7, 10, 14][i]
            count = n*300 + [0, 5, 5, 5, 65, 185][i]
            log += (f'sample {n} {step} {clock}\n'
                    f'state={state} app=22 codec=33 wifi=44 carrier=0 id=77 lock=3 focus={3 if lock else 77}\n'
                    f'356: {count} 0 0 0 0 0 0 0 MFC-0\nnum_inst: 1,\nDEC Normal, H264 Encoded Stream\n'
                    'now 22 22 I A/DevVideo: ')
            if lock:
                log += 'paused\n'
            else:
                log += f'position={8 if step == "before" else clock % 20}\ncodec-fd\n'
            if step == 'awake':
                log += 'gateway-ok\n'
            if i >= 4:
                log += 'image-ok\n'
    return log + boot + 'released\n'


class WakeTest(unittest.TestCase):
    @patch('tools.video.check_wake.check_image', return_value=0)
    def test_requires_locked_pause_and_live_return(self, image):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/'run.log'
            log = fixture()
            path.write_text(log)
            self.assertEqual(len(verify(root)[1]), 5)
            self.assertEqual(image.call_count, 10)
            for old, new in [('carrier=0', 'carrier=2'), ('focus=3', 'focus=77'), ('app=22', 'app=32'),
                             ('356: 305 ', '356: 306 '), ('position=14', 'position=10'), ('paused', 'position=4'),
                             ('gateway-ok', 'gateway-failed'), ('H264', 'HEVC'), ('image-ok', ''), ('released', '')]:
                with self.subTest(old=old), self.assertRaises(ValueError):
                    path.write_text(log.replace(old, new, 1))
                    verify(root)
