import unittest

from tools.camera.host.check_ipc import verify


def trace():
    lines = ['camera_private_binder=1', 'driver_source=synthetic',
             'camera_server=100 uid=3028', 'camera_client=101 uid=1000',
             'camera_allocator=remote', 'camera_allocator=remote']
    lines += [f'camera_call={n} uid=1000 pid=101' for n in (0, 1)]
    lines += ['host_version=1.0 callback=1', 'camera_call=2 uid=1000 pid=101']
    stamp = 1000000000
    for i in range(2):
        lines += ['camera_call=3 uid=1000 pid=101', 'camera_call=4 uid=1000 pid=101',
                  f'remote_device=1 remote_stream=1 index={i}']
        for j in range(1, 9):
            if j == 1 or (not i and j == 4):
                lines.append('remote_event=1 sender=3028')
            lines += ['remote_event=4 sender=3028',
                      f'driver_synthetic_frame={i} index={j} timestamp_ns={stamp} returned=1']
            stamp += 1
            if j == 8 or (not i and j == 3):
                lines.append('remote_event=2 sender=3028')
    return '\n'.join(lines + ['camera_host_exit=0 camera_client_exit=0',
                              'camera_binder_restored=1', 'CAMERA_BINDER_PAIR_OK', 'CLEAN'])


class CameraIPC(unittest.TestCase):
    def test_success(self):
        verify(trace())

    def test_reject_wrong_peer_or_frames(self):
        for a, b in [('server=100', 'server=101'), ('pid=101', 'pid=102'),
                     ('sender=3028', 'sender=1000'), ('remote_stream=1', 'remote_stream=0'),
                     ('1000000007', '1000000006'), ('returned=1', 'returned=0'),
                     ('remote_event=1', 'remote_event=4'), ('camera_allocator=remote', ''),
                     ('camera_binder_restored=1', ''), ('CLEAN', '')]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                verify(trace().replace(a, b, 1))
