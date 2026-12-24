import unittest

from tools.power.check_auto import check


def snapshot(state, mode, als):
    return f"""DISPLAY POWER MANAGER DUMP:
Display Id=0 State={state} Discount=1
Auto Adjust Brightness: {mode}
Opening sensors:
sensorType:GRAVITY 257
""" + ('sensorType:AMBIENT LIGHT 5\n' if als else '')


class AutoBrightnessTest(unittest.TestCase):
    def test_cycle(self):
        off = snapshot(2, 'OFF', False)
        on = snapshot(2, 'ON', True)
        sleep = snapshot(0, 'ON', False)
        start = 't=-1 auto=0 setting=179 device=179 panel=2521\n'
        log = off + start * 2 + 'enable=1\n' + on
        log += ''.join(f't={i} auto=1 setting=30 device=30 panel=418\n' for i in range(1, 13))
        log += sleep + on + start.replace('-1', '0') + 'rc=0\n' + off
        self.assertEqual(check(log, True)[-1], (179, 179, 2521))
        for bad in [log.replace(sleep, snapshot(0, 'ON', True)), log.replace(on, snapshot(2, 'ON', False)),
                    log.replace('panel=418', 'panel=2521'), log.replace('t=0 auto=0', 't=0 auto=1'),
                    log.replace('t=12', 't=13'), log.replace('rc=0', 'rc=4')]:
            with self.assertRaises(ValueError):
                check(bad, True)
