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


class LoopTest(unittest.TestCase):
    @patch('tools.video.check_wake.check_image', return_value=0)
    @patch('tools.video.check_loop.check_image', side_effect=lambda _, pos: pos // 4)
    def test_loop_requires_continuity_and_hardware(self, image, wake_image):
        from tools.video.check_loop import check_loop
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'run.log').write_text(fixture())
            path = root/'loop.log'
            log = 'pid=22 codec=33\n' + fixture().splitlines()[0] + '\n'
            events = [f'now 00:{i//60:02}:{i%60:02}.000 22 22 I A/DevVideo: position={(15+i)%24}\n'
                      for i in range(301)]
            (root/'events.log').write_text(''.join(events))
            for n in range(31):
                log += (f'capture=loop-{n+1}\n{115+n*10} 0\nVmRSS: 100 kB\n'
                        f'355: {2000+n*300} 0 0 0 0 0 0 0 MFC-0\n'
                        'DEC Normal, H264 Encoded Stream\n9 -> /dev/video6\n'
                        f'{events[n*10]}'
                        'now 33 34 I C/FCodec: PantherMFC decoded 60 1920x1080\n'
                        'success: snapshot display\nVmRSS: 200 kB\n')
            log += 'DONE\n'
            path.write_text(log)
            self.assertEqual(check_loop(root)['progress'], 300)
            self.assertEqual(image.call_count, 31)
            # A healthy final segment must not hide a frozen, focused window on an earlier wake.
            wake = root/'run.log'
            before, third = fixture().split('sample 3 resumed')
            wake.write_text(before + 'sample 3 resumed' + third.replace('position=10', 'paused', 1))
            with self.assertRaisesRegex(ValueError, 'wrong playback state'):
                check_loop(root)
            wake.write_text(fixture())
            for old, new in [('pid=22', 'pid=42'), ('6ad134d8', '6ad134d9'), ('loop-4', 'loop-5'),
                             ('355: 2300', '355: 2000'), ('position=1\n', 'position=15\n'),
                             ('VmRSS: 200', 'VmRSS: 0'), ('H264', 'HEVC'), ('DONE', '')]:
                with self.subTest(old=old), self.assertRaises(ValueError):
                    path.write_text(log.replace(old, new, 1))
                    check_loop(root)

            path.write_text(log)
            for replacement in ['', 'paused\n', events[2].replace('02.000', '05.000')]:
                with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                    (root/'events.log').write_text(''.join(events).replace(events[2], replacement))
                    check_loop(root)
