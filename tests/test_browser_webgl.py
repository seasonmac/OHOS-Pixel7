import unittest
from tools.graphics.browser.check import analyze


def trace():
    boot = '12345678-1234-1234-1234-123456789abc'
    lines = [boot, 'WakeupDevice is called', 'cold 1.10', 'StartMode: Cold', 'TotalTime: 600']
    focus = 'FOCUS 104 28 VmRSS: 400000 kB'
    lines.extend(['complete 4.10', focus, 'HOME', 'home_return 5.10', 'StartMode: Hot',
                  'TotalTime: 150', 'complete 8.10', focus, 'Current State: SLEEP',
                  'wake 10.10', 'WakeupDevice is called', 'RELAUNCH', 'complete 16.10', focus,
                  'ready', 'redirect', 'html'])
    for i, ms in enumerate((4000, 8000, 16000)):
        stamps = ','.join(str(1000 + 16600*j) for j in range(120))
        lines.append(f'sample {ms} {i},{stamps},345')
    lines.extend(['RESULT PASS_MALI_WEBGL2_360_345', 'PASS JS', boot, 'DONE'])
    return '\n'.join(lines)


class WebGLTest(unittest.TestCase):
    def test_timings(self):
        record = analyze(trace())
        self.assertFalse(record['auto_wake'])
        self.assertEqual(record['wake']['p95_us'], 16600)
        self.assertEqual(record['cold']['n'], 119)
        self.assertTrue(analyze(trace().replace('RELAUNCH', 'AUTO'))['auto_wake'])

    def test_transient_visibility(self):
        text = trace().replace('sample 16000', 'sample 13000 9,14,345\nsample 16000')
        self.assertEqual(analyze(text)['interrupted_frames'], [14])
        with self.assertRaises(ValueError):
            analyze(text.replace('9,14', '9,120'))

    def test_reject_incomplete_runs(self):
        for old, new in [('FOCUS 104', 'FOCUS 105'), ('360_345', '360_346'), ('PASS JS', 'html\nPASS JS'),
                         ('1000,17600', '1000,900'), ('16000 2', '8000 2'),
                         ('PASS_MALI_WEBGL2_360', 'CONTEXT_LOST'), ('HOME', 'Error Code:1'),
                         ('RELAUNCH', ''), ('StartMode: Hot', 'StartMode: Cold')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                analyze(trace().replace(old, new, 1))

    def test_swipe_resume(self):
        text = trace().replace('RELAUNCH', 'WAKE_LOCK\ngesture 13.10\nNo Error\nSWIPE')
        record = analyze(text)
        self.assertFalse(record['auto_wake'])
        self.assertEqual(record['swipe_to_sample_ms'], 2900)
        for invalid in [text.replace('WAKE_LOCK', ''), text.replace('No Error', 'RELAUNCH'),
                        text.replace('13.10', '09.10'), text.replace('13.10', '16.10')]:
            with self.assertRaises(ValueError):
                analyze(invalid)
