import unittest

from tools.power.check_feedback import optical


class FeedbackTest(unittest.TestCase):
    def test_phase_measurement(self):
        def event(msg):
            return f'12-25 00:00:00.000 42 42 I A01200/DevProbe: {msg}\n'
        log = 'pid=42\n418\n418\n418\n418\n' + event('load status=0') + event('opt proximity 100 5')
        for phase in range(4):
            for i in range(11):
                elapsed = 1000 if not i else 2000 + i * 140
                lux = 50 if not i else phase + 1
                log += event(f'opt light {phase} {elapsed} {phase*100+i+1} {lux}')
        log += event('opt stop 4') + 'sensorType:GRAVITY 257\nRestore brightness\n'
        self.assertEqual(optical(log), (418, 44, [5], [1, 2, 3, 4]))
        for bad in [log.replace('418', '96', 1), log.replace('opt light 2', 'opt light 1'),
                    log.replace('opt stop 4', 'opt stop 2'), log.replace('proximity', 'error'),
                    log.replace(' 2 1', ' 2 nan'), log + 'sensorType:AMBIENT LIGHT 5']:
            if bad != log:
                with self.assertRaises(ValueError):
                    optical(bad)
