import unittest
from tools.touch.check import check


def run_log():
    prefix = '12-25 01:18:45.000 3899 3899 I A01200/DevProbe: '
    records = ['PID 3899', 'fingerCount:2', 'fingerCount:2', 'fingerCount:3']
    records += records[1:] * 2
    records += ['DONE', prefix + 'pad area 360 x 764']
    for _ in range(3):
        for fingers, value in [(2,'pinch scale=2.425'), (2,'pinch scale=0.412'), (3,'pan3 dy=-233.3')]:
            records.append(prefix + value)
            records.append(prefix + f'pad fingers={fingers} moves=120 bad=0')
    return '\n'.join(records) + '\n'


class TouchTest(unittest.TestCase):
    def test_chord_and_direction(self):
        data = run_log()
        self.assertEqual(len(check(data)), 9)
        for a, b in [('3899', '5012'), ('DONE', ''), ('bad=0', 'bad=1'), ('-233', '233'),
                     ('2.425', 'nan'), ('0.412', '2.429'), ('fingers=3', 'fingers=2'),
                     ('fingerCount:2', 'fingerCount:1'), ('moves=120', 'moves=0'),
                     ('pinch scale=2.425', 'pad cancelled')]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                check(data.replace(a,b,1))

    def test_auto_rotation_requires_gravity_and_unsubscribe(self):
        from tools.touch.check import check_auto
        p = '12-25 01:18:45.000 3899 3899 I A01200/DevProbe: '
        log = '\n'.join(['PID 3899'] + ['Rotation: '+n for n in '01100'] +
                        ['Orientation: '+n for n in '2251'] +
                        ['sensorType:GRAVITY channelSize: '+n for n in '121'] +
                        ['DONE', p+'auto rotation on'] +
                        [p+'gravity 0.37, 6.63, 7.22  ·  R0']*4 +
                        [p+'auto rotation off', p+'gravity stopped samples=47 invalid=0'])
        self.assertEqual(check_auto(log), 47)
        for old,new in [('invalid=0','invalid=1'), ('0.37','7.22'), ('R0','R1'),
                        ('Orientation: 5','Orientation: 1'), ('channelSize: 2','channelSize: 1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check_auto(log.replace(old,new,1))
