"""Offline event validation. These artificial records are not hardware evidence."""
import unittest
from tools.camera.bridge.check_kit import verify


def fixture(synth, display=False, live=False, counts=None):
    kind = 'synthetic' if synth else 'cp2a'
    absent = 'hdf_camera=0 total=13'
    lines = [absent, 'kit_app_pid=302', 'kit_ready='+kind, absent, 'publish=0', 'hdf_camera=1 total=14']
    app = []
    for side in range(2):
        app += [f'{event}={side}' for event in ('receiver', 'input', 'opened', 'commit', 'start')]
        if display:
            lines += [f'synthetic_display camera={side} frame={i} pattern=gray4' for i in range(1, 9)]
            app += [f'surface={side} frame={i} score=16 transform={6+side} ended={int(i==8)} x=60 y=614'
                    for i in (1, 8)]
            app.append(f'display_side={side} errors=0')
            continue
        length = counts[side] if counts else 8
        if synth and counts:
            lines.extend(f'synthetic_command={op} camera={side} step={step}'
                         for step, op in enumerate([1, 3] + [4] * length + [2]))
        for i in range(length):
            stamp = (1000000000 if synth else 2000000000) + side * (120 if counts else 8) + i
            if not synth:
                lines += [f'hwl frame id={side} count=1 timestamp_ns={stamp} ready=1 error=0 flush=0',
                          f'bridge transfer={side} rc=0']
            if not live:
                app.append(f'stamp={side} index={i} ns={stamp}')
        if live:
            app.extend([f'live={side} began=1 ended=1', f'display_side={side} errors=0'])
            continue
        if counts:
            app.append(f'stopping={side} released={length}')
            app.append(f'drained={side} ended=1 released={length}')
        app.append(f'side={side} frames={length} errors=0')
    lines += [kind+'_reaped=1', 'remove=0', absent]
    lines += ['01-01 00:00:00.001 302 302 I A01200/KitProbe: '+s for s in app+['completed=2']]
    lines += [absent]
    if not synth:
        lines += ['hwl exit=0']
    return '\n'.join(lines)


class KitTest(unittest.TestCase):
    def test_display(self):
        data = fixture(True, True)
        verify(data, display=True)
        for old, new in [('score=16', 'score=15'), ('transform=7', 'transform=6'),
                         ('frame=8 score', 'frame=1 score'), ('ended=1', 'ended=0'),
                         ('frame=2 pattern', 'frame=1 pattern')]:
            with self.subTest(case=old), self.assertRaises(ValueError):
                verify(data.replace(old, new, 1), display=True)
        for synth in (False, True):
            with self.assertRaises(ValueError):
                verify(data, synth)
            with self.assertRaises(ValueError):
                verify(fixture(synth), display=True)

    def test_surface_callbacks(self):
        for synth in (False, True):
            data = fixture(synth, live=True)
            verify(data, synth, live=True)
            for old in ('began=1', 'ended=1', 'display_side=1 errors=0'):
                with self.assertRaises(ValueError):
                    verify(data.replace(old, 'invalid', 1), synth, live=True)
            with self.assertRaises(ValueError):
                verify(data, not synth, live=True)
            with self.assertRaises(ValueError):
                verify(data, synth)
        with self.assertRaises(ValueError):
            verify(fixture(False, live=True).replace('transfer=1 rc=0','transfer=1 rc=1'), live=True)

    def test_client_stops_stream(self):
        for synth in (True, False):
            data = fixture(synth, counts=(24, 31))
            verify(data, synth, stream=True)
            for old in ['stopping=1', 'index=23 ', 'released=24', 'frames=31']:
                with self.subTest(old=old), self.assertRaises(ValueError):
                    verify(data.replace(old, 'invalid', 1), synth, stream=True)
            for n in (0, 8, 23, 120):
                with self.assertRaises(ValueError):
                    verify(fixture(synth, counts=(n, 24)), synth, stream=True)
            with self.assertRaises(ValueError):
                verify(data, synth)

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
