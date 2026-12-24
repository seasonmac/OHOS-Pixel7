import unittest

from tools.ble.check import check
from tools.graphics.launch import analyze


class BleTest(unittest.TestCase):
    def test_scan(self):
        lines = ['initial permission=-1']
        lines.extend(f'round={n} state=2 ms=5020 reports=10 valid=9 late=0' for n in range(1, 4))
        lines.append('done')
        log = '\n'.join('date time 42 43 I tag/DevProbe: BLE '+line for line in lines)
        self.assertEqual(check(log), [9, 9, 9])
        for key, bad in [('valid=9', 'valid=0'), ('late=0', 'late=1'), ('round=2', 'round=3'),
                         ('42 43', '52 53'), ('done', 'error=201')]:
            with self.assertRaises(ValueError):
                check(log.replace(key, bad, 1))

    def test_launch(self):
        boot = '01234567-0123-0123-0123-0123456789ab\n'
        raw = boot
        for n in range(1, 6):
            raw += f'ROUND {n}\n'
            for mode, t in [('Cold', 0), ('Hot', 2)]:
                raw += f'''BEGIN 12-25 02:00:{n}{t}.000
StartMode: {mode}
BundleName: org.panther.devprobe
TotalTime: 201
start ability successfully.
RETURN 12-25 02:00:{n}{t}.240
FOCUS 30{n} {n} VmRSS: 200000 kB
PANEL 2521 90
'''
                if mode == 'Cold':
                    raw += f'''12-25 02:00:{n}0.300 301 301 I x/DevProbe: load status=0
12-25 02:00:{n}0.310 301 301 I x/DevProbe: BLE initial permission=-1
12-25 02:00:{n}0.320 301 301 I x/Ace: ArkUi flush first frame messages.
12-25 02:00:{n}0.340 936 936 I x/WMSStartupPage: FirstFrameCallback come, id: {n}
'''.replace('301 301', f'30{n} 30{n}')
        raw += boot+'DONE\n'
        self.assertEqual([r['first'] for r in analyze(raw)], [340]*5)
        from tools.graphics.launch_compare import compare
        main = raw.replace('BLE initial permission=-1', 'page ready')
        updated = main.replace(' 30', ' 40').replace('200000 kB', '180000 kB')
        self.assertEqual(compare(main, updated)['rss'], (200000, 180000, -20000))
        for bad_run in [main, updated.replace('2521', '2500'),
                        updated.replace('01234567-', '11234567-'), raw]:
            with self.assertRaises(ValueError):
                compare(main, bad_run)
        for key, bad in [('id: 3', 'id: 4'), ('2521', '145'), ('FOCUS 301', 'FOCUS 400'),
                         ('Hot', 'Cold'), ('DONE', 'ERROR')]:
            with self.assertRaises(ValueError):
                analyze(raw.replace(key, bad, 1))
