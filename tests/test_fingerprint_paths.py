import subprocess
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1]/'tools/fingerprint/paths-device.sh'


def check(data):
    script = SCRIPT.read_text().replace('done < /proc/bus/input/devices', 'done')
    return subprocess.run(['sh', '-c', script], text=True, input=data, capture_output=True)


class TouchMatch(unittest.TestCase):
    def test_filters_and_binding(self):
        result = check("""I: Bus=0000
U: Uniq=google_touchscreen
H: Handlers=event4 fth_touch
B: EV=b

I: Bus=0000
U: Uniq=google_touchscreen-extra
H: Handlers=event7
B: EV=10000b

I: Bus=0000
U: Uniq=google_touchscreen
H: Handlers=fth_touch
B: EV=3

I: Bus=0000
U: Uniq=private_device
H: Handlers=fth_touch
B: EV=b
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith('fth_eligible=2\nfth_bound=1\n'))
        self.assertNotIn('private_device', result.stdout)

    def test_invalid(self):
        for data in ('', 'I: Bus=0000\nU: Uniq=google_touchscreen\nB: EV=?\n'):
            self.assertNotEqual(check(data).returncode, 0)
