"""Check the two-process synthetic HDI transport separately from CP2A."""
import re
import sys
from pathlib import Path


def verify(text):
    lines = text.splitlines()

    def require(ok, name):
        if not ok:
            raise ValueError('camera IPC: ' + name)

    def process(role, uid):
        matches = [re.fullmatch(f'camera_{role}=([1-9][0-9]+) uid={uid}', row)
                   for row in lines if row.startswith('camera_'+role+'=')]
        require(len(matches) == 1 and matches[0], role)
        return int(matches[0][1])

    server = process('server', 3028)
    client = process('client', 1000)
    require(server != client and min(server, client) > 1, 'not a process pair')
    for marker in ['camera_private_binder=1', 'driver_source=synthetic', 'host_version=1.0 callback=1',
                   'camera_host_exit=0 camera_client_exit=0', 'camera_binder_restored=1',
                   'CAMERA_BINDER_PAIR_OK', 'CLEAN']:
        require(lines.count(marker) == 1, marker)
    require(lines.count('camera_allocator=remote') >= 2, 'allocator')
    require([x for x in lines if x.startswith('camera_call=')] ==
            [f'camera_call={code} uid=1000 pid={client}' for code in [0, 1, 2, 3, 4, 3, 4]], 'host calls')
    events = []
    for index, start, count in [(0, 1, 3), (0, 4, 5), (1, 1, 8)]:
        if start == 1:
            events.append(f'remote_device=1 remote_stream=1 index={index}')
        events.append('remote_event=1 sender=3028')
        for frame in range(start, start+count):
            events.append('remote_event=4 sender=3028')
            stamp = 1000000000 + 8*index + frame - 1
            events.append(f'driver_synthetic_frame={index} index={frame} timestamp_ns={stamp} returned=1')
        events.append('remote_event=2 sender=3028')
    require([x for x in lines if x.startswith(('remote_', 'driver_synthetic_frame='))] == events,
            'stream identity, callback order or frame return')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).read_text())
