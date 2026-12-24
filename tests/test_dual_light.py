import unittest

from tools.power.dual_light import compare


class DualLightTest(unittest.TestCase):
    def test_matching_epochs_and_restore(self):
        prefix = '12-25 00:00:00.000 42 42 I A01200/DevProbe: '
        lines = ['pid=42', *['418']*4, prefix+'load status=0', prefix+'opt proximity 100 5',
                 'start 9 0', 'start 48 0']
        for index in range(40):
            stamp = index + 1
            phase = index // 10
            lines.append(f'sample 9 {index} {stamp} 15 {phase}' + ' 0'*14)
            lines.append(prefix + f'opt light {phase} {2000 + index % 10 * 140} {stamp} {phase}')
            if index % 10 == 5:
                lines.append(f'sample 48 {phase} {stamp} 16 5 6 7' + ' 0'*13)
        lines.extend(['stop 9 0', 'count 9 40', 'stop 48 0', 'count 48 4', prefix+'opt stop 4',
                      'sensorType:GRAVITY ', 'Restore brightness', 'SuspendDevice is called'])
        for state in (2, 0):
            lines.extend([f'Display Id=0 State={state} Discount=1 Brightness=179',
                          'DeviceBrightness=179', 'Auto Adjust Brightness: OFF'])
        log = '\n'.join(lines) + '\npanel=2521\n'
        panel, values, fields = compare(log)
        self.assertEqual((panel, values), (418, [0, 1, 2, 3]))
        self.assertEqual(fields[48][1][:4], (1, 5, 6, 7))
        for old, new in [('count 9 40', 'count 9 39'), ('DeviceBrightness=179', 'DeviceBrightness=197'),
                         ('sample 9 0 1 15 0', 'sample 9 0 1 15 3'), ('stop 48 0', 'stop 48 1'),
                         ('sample 48 1 16', 'sample 48 1 6'), ('panel=2521', 'panel=2762')]:
            with self.assertRaises(ValueError):
                compare(log.replace(old, new, 1))
