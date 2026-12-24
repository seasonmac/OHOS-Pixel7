from datetime import datetime, timedelta
import unittest

from tools.power.auto_content import paired


class AutoContentTest(unittest.TestCase):
    def test_alignment_and_cleanup(self):
        def clock(ms):
            t = datetime(2000, 12, 25, 6, 0, 58) + timedelta(milliseconds=ms)
            return t.strftime('%m-%d %H:%M:%S.%f')[:-3]

        def event(ms, text):
            return f'{clock(ms)} 42 42 I A01200/DevProbe: {text}\n'

        restored = 'auto=0 setting=179 device=179 panel=2521\n'
        log = f'pid=42\nsample={clock(1000)}\nt=-1 {restored}enable=1\n'
        for i in range(1, 13):
            log += f'sample={clock(1000+i*1000)}\nt={i} auto=1 setting=7 device=7 panel=96\n'
        log += f'sample={clock(16000)}\nt=0 {restored}'
        for ms in range(0, 16000, 100):
            log += event(ms, f'opt light {ms//4000} {ms%4000} {ms+1} 1.1')
        log += event(16000, 'opt stop 4')
        log += 'DeviceBrightness=179\nAuto Adjust Brightness: OFF\nsensorType:GRAVITY \nSuspendDevice is called\n'
        rows = paired(log)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[2], (3, 1, 0, 1.1, 7, 7, 96))
        with self.assertRaises(ValueError):
            paired(log, expected=1)
        with self.assertRaises(ValueError):
            paired(log + 'OverrideBrightness=10')
        for bad in ('opt stop 4', 't=0 auto=0', 'SuspendDevice', 't=4 auto=1', 'DeviceBrightness=179'):
            with self.assertRaises(ValueError):
                paired(log.replace(bad, 'missing'))
