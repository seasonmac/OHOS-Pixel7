"""Exercise broker teardown without a real process signal or device."""
from pathlib import Path
import subprocess
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1]/'tools/gnss'


class CleanupTest(unittest.TestCase):
    def exercise(self, maps, cmd):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name, pid in [('gpsd', 111), ('lhd', 222)]:
                (root/(name+'.pid')).write_text(str(pid))
                proc = root/'proc'/str(pid)
                proc.mkdir(parents=True)
                (proc/'maps').write_text(f'1234 r-xp 00 01:01 123 {root}/{maps[name]}\n')
            helpers = (SRC/'receiver.sh').read_text().replace('/proc/', './proc/')
            # Never call the real kill builtin, even if shell function lookup differs.
            helpers = helpers.replace('kill -', 'record_signal -')
            script = """set -eu
record_signal() { echo "signal=$1 pid=$2"; }
sleep() { :; }
""" + helpers + '\n' + cmd
            return subprocess.run(['sh', '-c', script], cwd=root, capture_output=True,
                                  text=True, timeout=3)

    def test_exact_mapping_only(self):
        result = self.exercise({'gpsd': 'gpsd.so', 'lhd': 'lhd'}, 'receiver_shutdown')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ['after_cleanup=lhd', 'signal=-TERM pid=222', 'signal=-KILL pid=222'])

    def test_recheck_before_escalation(self):
        result = self.exercise({'gpsd': 'gpsd', 'lhd': 'lhd'}, '''
sleep() { echo other >"./proc/$child/maps"; }
receiver_shutdown
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('KILL', result.stdout)
        self.assertEqual(result.stdout.count('signal=-TERM'), 2)

    def test_early_failure_still_waits(self):
        device = (SRC/'session-device.sh').read_text()
        trap = device[device.index("    trap 'rc=$?"):device.index('\nfi\nrun lhd')]
        result = self.exercise({'gpsd': 'gpsd', 'lhd': 'lhd'}, trap + '''
wait() { echo "wait=$1"; }
gp=901
lp=902
echo "0" >gpsd.pid
exit 6
''')
        self.assertEqual(result.returncode, 6, result.stderr)
        self.assertNotIn('pid=0', result.stdout)
        self.assertIn('signal=-TERM pid=222', result.stdout)
        self.assertEqual(result.stdout.splitlines()[-2:], ['wait=901', 'wait=902'])

    def test_only_owned_timed_locks_after_idle(self):
        control = (SRC/'session-control.sh').read_text()
        body = control[control.index('    if test "${adapter:-0}"'):control.index('    sleep 1')]
        body = body.replace('/sys/power/wake_lock', 'locks').replace('>/sys/power/wake_unlock', '>>released')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'locks').write_text('panther_gnss_LHD2 panther_gnss_GPSD other panther_gnss_SUPL\n')
            for adapter, busy, expected in [
                (1, 0, []), (2, 1, []), (2, 0, ['panther_gnss_GPSD', 'panther_gnss_SUPL'])
            ]:
                (root/'released').write_text('')
                (root/'sspmcureq').write_text(str(busy))
                subprocess.run(['sh', '-ec', f'spi=.\nadapter={adapter}\n' + body],
                               cwd=root, capture_output=True, check=True, timeout=3)
                self.assertEqual((root/'released').read_text().splitlines(), expected)
