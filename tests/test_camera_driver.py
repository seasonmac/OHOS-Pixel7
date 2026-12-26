"""Offline event grammar fixtures. These rows never stand in for a device run."""
import contextlib
import io
import unittest

from tools.camera.bridge.check_driver import check, check_events, parse_args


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


def binder_events():
    # Simulate an interleaving of HWL and driver messages for the parser only.
    rows = ['camera_private_binder=1']
    for line in repeat_events().splitlines():
        if line == 'dispatch=2 rc=0':
            rows.extend(['camera_server=200 uid=3028', 'camera_client=201 uid=1000',
                         'driver_command=17152 rc=0', 'camera_call=0 uid=1000 pid=201',
                         'dispatch=0 rc=0', 'camera_call=1 uid=1000 pid=201', 'dispatch=1 rc=0',
                         'host_version=1.0 callback=1', 'camera_call=2 uid=1000 pid=201'])
        elif line == 'dispatch=3 rc=0':
            rows.append('camera_call=3 uid=1000 pid=201')
        elif line.startswith('hwl session begin'):
            camera = int(line[-1])
            rows.extend(['camera_call=4 uid=1000 pid=201', f'hwl device id={camera} rc=0 valid=1',
                         f'hwl characteristics id={camera} rc=0 valid=1', f'hwl tags id={camera} rc=0/0/0/0',
                         f'hwl metadata id={camera} facing={1-camera} orientation=90 active=0,0,1000,1000 '
                         'entries=10 streams=1', f'hwl output id={camera} format=35 size=640x480'])
        elif line.startswith('hwl request'):
            rows.extend([f'hwl buffer id={camera} allocation=0 managed=1', line,
                         f'hwl pool id={camera} capacity=8 issued=2 returned_mask=3'])
            continue
        elif line.startswith('driver_cp2a_frame'):
            if 'index=1 ' in line or (camera == 0 and 'index=4 ' in line):
                rows.append('remote_event=1 sender=3028')
            rows.append('remote_event=4 sender=3028')
        elif line.startswith('driver_repeat_end'):
            rows.append('remote_event=2 sender=3028')
        elif line == 'hwl exit=0':
            rows.extend(['camera_host_exit=0 camera_client_exit=0', 'camera_binder_restored=1',
                         'CAMERA_BINDER_PAIR_OK'])
        if line == 'driver_command=1 rc=0' and rows[-1] == 'dispatch=4 rc=0':
            rows.extend([line, f'remote_device=1 remote_stream=1 index={camera}'])
        else:
            rows.append(line)
    return '\n'.join(rows).replace('bridge transfer=0 rc=0', 'bridge transfer=0 rc=0\n' +
                                     'camera_allocator=remote\n' * 2, 1)


def full_binder_events():
    boot = "00000000-0000-0000-0000-000000000000\n11\n12\n"
    setup = """hwl mali sysfs=10:106
hwl Janeiro bound
hwl GXP bound
hwl edgetpu class=janeiro private=1 dev=1:2
hwl gxp class=gxp private=1 dev=1:3
hwl lwis idle=24 bound=24
hwl binderfs private=1 protocol=8 manager=absent
hwl mali private=1 node=10:106 access=rw
hwl power dispatch remote=1 ok=1 supported=0 death=0
hwl isolated uid=65534 binder=private configs=1
hwl create begin
hwl property ro.board.platform=gs201
hwl property ro.boot.hw.soc.rev=2
hwl property persist.vendor.camera.segmenter.enable_dsp=false
Rectiface creates CL segmenter.
hwl path open errno=0 /dev/gxp
hwl create returned nonnull=1
hwl ids rc=0 count=2
hwl id index=0 value=0
hwl id index=1 value=1
hwl wrapped valid=1 moved=1"""
    driver = binder_events().replace('driver_bind=0', 'driver_bind=0\n' + setup).replace(
        'hwl session begin id=0', 'hwl session begin id=0\nhwl allocator pixel local=1\nhwl mapper pixel loaded')
    return boot + driver + '\nhwl lwis idle=24 bound=0\nhwl firmware path restored\nREBOOT_REQUIRED'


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

    def test_private_binder(self):
        sample = full_binder_events()
        check(sample, repeat=True, binder=True)
        moved = sample.replace('camera_allocator=remote\n', '', 1).replace(
            'remote_event=4 sender=3028', 'remote_event=4 sender=3028\ncamera_allocator=remote', 1)
        check(moved, repeat=True, binder=True)
        for before, after in [
            ('camera_private_binder=1', 'camera_private_binder=0'),
            ('camera_client=201', 'camera_client=200'),
            ('pid=201', 'pid=202'),
            ('driver_source=cp2a', 'driver_source=synthetic'),
            ('dispatch=1 rc=0', 'dispatch=1 rc=-1'),
            ('driver_command=17152 rc=0', ''),
            ('host_version=1.0 callback=1', 'host_version=1.0 callback=0'),
            ('camera_allocator=remote', ''),
            ('remote_device=1', 'remote_device=0'),
            ('remote_stream=1', 'remote_stream=0'),
            ('remote_event=1 sender=3028', 'remote_event=1 sender=1000'),
            ('remote_event=4 sender=3028', 'remote_event=2 sender=3028'),
            ('remote_event=2 sender=3028', ''),
            ('driver_cp2a_frame=', 'driver_synthetic_frame='),
            ('returned_mask=3', 'returned_mask=1'),
            ('returned=8', 'returned=7'),
            ('camera_client_exit=0', 'camera_client_exit=1'),
            ('camera_binder_restored=1', ''),
            ('CAMERA_BINDER_PAIR_OK', 'CAMERA_BINDER_PAIR_OK\nCAMERA_BINDER_PAIR_OK'),
            ('worker_ok=1', 'worker_ok=0'),
            ('REBOOT_REQUIRED', ''),
        ]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                check(sample.replace(before, after, 1), repeat=True, binder=True)
        with self.assertRaises(ValueError):
            check_events(sample, repeat=True)
        with self.assertRaises(ValueError):
            check_events(repeat_events(), repeat=True, binder=True)

    def test_cli_requires_explicit_binder_repeat(self):
        self.assertTrue(parse_args(['log', '--repeat', '--binder']).binder)
        self.assertTrue(parse_args(['log', '1']).repeat)
        self.assertFalse(parse_args(['log', '0']).repeat)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_args(['log', '--binder'])
