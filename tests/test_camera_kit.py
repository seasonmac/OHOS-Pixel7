"""Offline event validation. These artificial records are not hardware evidence."""
import unittest
from tools.camera.bridge.check_kit import verify


def fixture(synth):
    kind = 'synthetic' if synth else 'cp2a'
    absent = 'hdf_camera=0 total=13'
    lines = [absent, 'kit_app_pid=302', 'kit_ready='+kind, absent, 'publish=0', 'hdf_camera=1 total=14']
    app = []
    for side in range(2):
        app += [f'{event}={side}' for event in ('receiver', 'input', 'opened', 'commit', 'start')]
        for i in range(8):
            stamp = (1000000000 if synth else 2000000000) + side * 8 + i
            if not synth:
                lines += [f'hwl frame id={side} count=1 timestamp_ns={stamp} ready=1 error=0 flush=0',
                          f'bridge transfer={side} rc=0']
            app.append(f'stamp={side} index={i} ns={stamp}')
        app.append(f'side={side} frames=8 errors=0')
    lines += [kind+'_reaped=1', 'remove=0', absent]
    lines += ['01-01 00:00:00.001 302 302 I A01200/KitProbe: '+s for s in app+['completed=2']]
    lines += [absent]
    if not synth:
        lines += ['hwl exit=0']
    return '\n'.join(lines)


class KitTest(unittest.TestCase):
    def test_both_sources(self):
        for synth in (False, True):
            data = fixture(synth)
            verify(data, synth)
            with self.assertRaises(ValueError):
                verify(data, not synth)

    def test_reject_wrong_launch_or_incomplete_cleanup(self):
        for old, new in [('kit_app_pid=302', 'kit_app_pid=100'), ('cp2a_reaped=1', 'cp2a_reaped=0'),
                         ('remove=0', 'remove=1'), ('completed=2', 'app_failed=1'),
                         ('index=1 ns=2000000001', 'index=1 ns=2000000000'),
                         ('transfer=0 rc=0', 'transfer=0 rc=1'), ('frames=8 errors=0', 'frames=8 errors=1'),
                         ('timestamp_ns=2000000002', 'timestamp_ns=2000000001'),
                         ('hwl exit=0', 'synthetic_command=1\nhwl exit=0')]:
            with self.subTest(case=old), self.assertRaises(ValueError):
                verify(fixture(False).replace(old, new, 1))
