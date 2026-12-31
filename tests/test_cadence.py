import unittest

from tools.graphics.cadence import analyze


def trace():
    mode = 'activeMode: 1080x2400, refreshRate='
    lines = [mode+'90', mode+'60', 'devprobe0 0 42 16', 'period 16666666']
    for i in range(21):
        lines.append(f'panel {100+i} 60 {i*60} {min(i, 9)*60} 0 0 0')
    for i in range(241):
        t = 100000000000+i*16666666
        lines.append(f'tick {t} {t+10000}')
    lines.extend(['vsync-rc=0', '12-24 10:00:01.001 42 42 I DevProbe: sweep start',
                  '12-24 10:00:11.010 42 42 I DevProbe: sweep complete',
                  'DONE', 'restored 90', mode+'90'])
    return '\n'.join(lines)


class CadenceTest(unittest.TestCase):
    def test_completion(self):
        self.assertTrue(analyze(trace(), 60)['callback_in_window'])
        self.assertFalse(analyze(trace().replace('11.010', '21.010'), 60)['callback_in_window'])

    def test_missing_evidence(self):
        for token in ['restored 90', 'vsync-rc=0', 'tick ', 'panel ', 'sweep start', 'devprobe0']:
            with self.subTest(token=token), self.assertRaises(ValueError):
                analyze(trace().replace(token, '', 1), 60)
