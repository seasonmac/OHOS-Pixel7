"""Offline event grammar fixtures. These rows never stand in for a device run."""
import unittest

from tools.camera.bridge.check_driver import check, check_events


def events():
    rows = ['driver_source=cp2a', 'driver_bind=0', 'dispatch=2 rc=0']
    for i, name in enumerate(('lcam001', 'lcam002')):
        t = 12345 + i
        rows.extend([
            'dispatch=3 rc=0', f'hwl session begin id={i}', f'hwl session id={i} rc=0 valid=1',
            'dispatch=4 rc=0', 'driver_command=1 rc=0', 'driver_command=1 rc=0', 'driver_command=2 rc=0',
            f'hwl configure begin id={i} stream=0 format=35 size=640x480',
            f'hwl configure id={i} rc=0 single=1',
            f'hwl configured id={i} stream=0 format=35 max=8 producer=131072 consumer=0',
            'driver_command=4 rc=0', 'driver_command=5 rc=0', 'driver_command=6 rc=0',
            f'hwl request id={i} rc=0 accepted=1',
            f'hwl frame id={i} count=1 timestamp_ns={t} ready=1 error=0 flush=0',
            f'bridge transfer={i} rc=0', 'driver_command=8 rc=0', 'driver_command=7 rc=0',
            f'driver_cp2a={i} callbacks=3 surface_events=1 timestamp_ns={t} returned=1 detached=1',
            'driver_command=3 rc=0', f'hwl session released id={i}',
            f'hwl device released id={i} result=0', 'driver_command=7 rc=0',
            f'driver_config={name} stream=1 size=640x480 max=8 released=1 closed=1',
            f'driver_id={name} tags=9 bytes=213',
        ])
    return '\n'.join(rows + ['DRIVER_OK cameras=2 released=1', 'driver_config_rc=0 worker_ok=1', 'hwl exit=0'])


def repeat_events():
    rows = []
    for line in events().splitlines():
        if line.startswith('hwl request'):
            i = int(line.split('id=')[1][0])
            n = 0
            for capture, count in ([(11, 8)] if i else [(11, 3), (12, 5)]):
                rows.append(f'driver_repeat_begin={i} capture={capture}')
                for _ in range(count):
                    n += 1
                    t = 1000 + 8 * i + n
                    rows.extend([line, f'hwl frame id={i} count=1 timestamp_ns={t} ready=1 error=0 flush=0',
                                 f'bridge transfer={i} rc=0',
                                 f'driver_cp2a_frame={i} index={n} timestamp_ns={t} returned=1'])
                if n == 3:
                    rows.append('driver_command=9 rc=0')
                rows.append(f'driver_repeat_end={i} capture={capture} frames={count} rc=0')
        elif line.startswith('driver_cp2a='):
            rows.append(f'driver_cp2a_repeat={i} surface_events=8 returned=8 detached=1')
        elif not line.startswith(('hwl frame', 'bridge transfer', 'driver_command=8')):
            rows.append(line)
    return '\n'.join(rows)


class DriverCaptureTest(unittest.TestCase):
    def test_event_order_requires_complete_hardware_provenance(self):
        check_events(events())
        with self.assertRaises(ValueError):
            check(events())  # No HWL isolation, buffer pool or cleanup evidence.

    def test_reject_synthetic_and_mismatched_evidence(self):
        for before, after in [
            ('driver_source=cp2a', 'driver_source=synthetic'),
            ('driver_bind=0', 'driver_bind=0\nsource=synthetic'),
            ('dispatch=4 rc=0', 'dispatch=4 rc=1'),
            ('driver_command=8 rc=0', 'driver_command=8 rc=0\ndriver_command=8 rc=0'),
            ('driver_cp2a=0', 'driver_capture=0'),
            ('bridge transfer=0 rc=0', 'bridge transfer=1 rc=0'),
            ('12345 returned', '12346 returned'),
            ('12346', '12345'),
            ('returned=1', 'returned=0'),
            ('surface_events=1', 'surface_events=0'),
            ('max=8 released', 'max=4 released'),
            ('lcam002', 'lcam001'),
            ('worker_ok=1', 'worker_ok=0'),
        ]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                check_events(events().replace(before, after))

    def test_repeat_cancel_resume_and_surface(self):
        sample = repeat_events()
        check_events(sample, repeat=True)
        with self.assertRaises(ValueError):
            check(sample, repeat=True)
        for text, repeat in [(sample, False), (events(), True)]:
            with self.assertRaises(ValueError):
                check_events(text, repeat)
        for before, after in [
            ('driver_cp2a_frame=', 'driver_synthetic_frame='),
            ('driver_command=9 rc=0', ''),
            ('capture=12', 'capture=11'),
            ('frames=5', 'frames=8'),
            ('1004', '1003'),
            ('index=8', 'index=7'),
            ('1008 returned', '1009 returned'),
            ('surface_events=8', 'surface_events=7'),
            ('returned=8', 'returned=7'),
            ('bridge transfer=1 rc=0', 'bridge transfer=1 rc=1'),
        ]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                check_events(sample.replace(before, after, 1), repeat=True)
