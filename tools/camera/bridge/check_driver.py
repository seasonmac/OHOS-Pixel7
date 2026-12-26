"""Require the complete CP2A HWL lifecycle AND the matching HDF IPC calls."""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hwl import check as check_hwl


def check_events(text, repeat=False, binder=False):
    if binder and not repeat:
        raise ValueError('private Binder requires repeating capture')
    prefixes = ('driver_', 'DRIVER_', 'dispatch=', 'source=', 'bridge ', 'VDI_OK', 'repeat_',
                'camera_', 'remote_', 'host_version=', 'host_status=', 'CAMERA_BINDER_',
                'hwl session ', 'hwl device released ', 'hwl configure', 'hwl request ', 'hwl frame ', 'hwl exit=')
    if binder:
        prefixes += ('hwl device id=', 'hwl pool ', 'hwl buffer ')
    rows = iter(row for row in text.splitlines() if row.startswith(prefixes))
    allocator_active = False
    allocator_calls = 0

    def expect(pattern):
        nonlocal allocator_calls
        row = next(rows, '')
        # Surface can initialize the allocator independently on either side
        # of the transport. Its Get calls do not serialize with HWL events.
        while allocator_active and row == 'camera_allocator=remote':
            allocator_calls += 1
            row = next(rows, '')
        found = re.fullmatch(pattern, row)
        if not found:
            raise ValueError(f'expected {pattern}, got {row!r}')
        return found

    if binder:
        expect('camera_private_binder=1')
    expect('driver_source=cp2a')
    expect('driver_bind=0')
    if binder:
        server = expect('camera_server=([1-9][0-9]*) uid=3028')[1]
        client = expect('camera_client=([1-9][0-9]*) uid=1000')[1]
        if server == client or not all(1 < int(pid) < 2**31 for pid in (server, client)):
            raise ValueError('invalid Binder process pair')
        expect('driver_command=17152 rc=0')
        allocator_active = True
        for cmd in (0, 1):
            expect(f'camera_call={cmd} uid=1000 pid={client}')
            expect(f'dispatch={cmd} rc=0')
        expect(r'host_version=1\.0 callback=1')
        expect(f'camera_call=2 uid=1000 pid={client}')
    expect('dispatch=2 rc=0')
    last = 0
    for camera in range(2):
        hdi = f'lcam00{camera + 1}'
        if binder:
            expect(f'camera_call=3 uid=1000 pid={client}')
        expect('dispatch=3 rc=0')
        if binder:
            expect(f'camera_call=4 uid=1000 pid={client}')
            expect(f'hwl device id={camera} rc=0 valid=1')
        expect(f'hwl session begin id={camera}')
        expect(f'hwl session id={camera} rc=0 valid=1')
        expect('dispatch=4 rc=0')
        expect('driver_command=1 rc=0')
        if binder:
            expect(f'remote_device=1 remote_stream=1 index={camera}')
        for command in [1, 2]:
            expect(f'driver_command={command} rc=0')
        expect(f'hwl configure begin id={camera} stream=0 format=35 size=640x480')
        expect(f'hwl configure id={camera} rc=0 single=1')
        limit = expect(f'hwl configured id={camera} stream=0 format=35 max=([1-8]) producer=[0-9]+ consumer=[0-9]+')[1]
        for command in [4, 5, 6]:
            expect(f'driver_command={command} rc=0')
        captures = ((11, 3), (12, 5)) if camera == 0 else ((11, 8),)
        total = 0
        for capture, count in (captures if repeat else ((11, 1),)):
            if repeat:
                expect(f'driver_repeat_begin={camera} capture={capture}')
            for offset in range(count):
                if binder:
                    expect(f'hwl buffer id={camera} allocation=0 managed=[01]')
                expect(f'hwl request id={camera} rc=0 accepted=1')
                if binder:
                    # check_hwl validates capacity, managed mode and returned mask.
                    expect(f'hwl pool id={camera} capacity=[1-8] issued=[1-8] returned_mask=[1-9][0-9]*')
                stamp = expect(f'hwl frame id={camera} count=1 timestamp_ns=([1-9][0-9]*) ready=1 error=0 flush=0')[1]
                if not last < int(stamp) < 2**63:
                    raise ValueError('invalid CP2A shutter')
                last = int(stamp)
                expect(f'bridge transfer={camera} rc=0')
                if binder:
                    if not offset:
                        expect('remote_event=1 sender=3028')
                    expect('remote_event=4 sender=3028')
                total += 1
                if repeat:
                    expect(f'driver_cp2a_frame={camera} index={total} timestamp_ns={stamp} returned=1')
            if repeat:
                if total < 8:
                    expect('driver_command=9 rc=0')
                if binder:
                    expect('remote_event=2 sender=3028')
                expect(f'driver_repeat_end={camera} capture={capture} frames={count} rc=0')
            else:
                expect('driver_command=8 rc=0')
        expect('driver_command=7 rc=0')
        if repeat:
            expect(f'driver_cp2a_repeat={camera} surface_events=8 returned=8 detached=1')
        else:
            expect(f'driver_cp2a={camera} callbacks=3 surface_events=1 timestamp_ns={stamp} returned=1 detached=1')
        expect('driver_command=3 rc=0')
        expect(f'hwl session released id={camera}')
        expect(f'hwl device released id={camera} result=0')
        expect('driver_command=7 rc=0')
        expect(f'driver_config={hdi} stream=1 size=640x480 max={limit} released=1 closed=1')
        expect(f'driver_id={hdi} tags=9 bytes=[1-9][0-9]*')
    allocator_active = False
    expect('DRIVER_OK cameras=2 released=1')
    expect('driver_config_rc=0 worker_ok=1')
    if binder:
        if allocator_calls < 2:
            raise ValueError('missing remote allocator evidence')
        expect('camera_host_exit=0 camera_client_exit=0')
        expect('camera_binder_restored=1')
        expect('CAMERA_BINDER_PAIR_OK')
    expect('hwl exit=0')
    if next(rows, None) is not None:
        raise ValueError('unexpected extra driver or HWL event')


def check(text, repeat=False, binder=False):
    check_hwl(text, config=True, lwis=True, binder=True, mali=True, janeiro=True, gxp=True, cl=True,
              metadata=True, session=True, mapper=True, configure=True, frame=True, burst=repeat)
    check_events(text, repeat, binder)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('log', type=Path)
    parser.add_argument('legacy_repeat', nargs='?', choices=('0', '1'))
    parser.add_argument('--repeat', action='store_true')
    parser.add_argument('--binder', action='store_true')
    args = parser.parse_args(argv)
    if args.legacy_repeat is not None and (args.repeat or args.binder):
        parser.error('use --repeat instead of combining positional and named flags')
    if args.binder and not args.repeat:
        parser.error('--binder requires --repeat')
    args.repeat |= args.legacy_repeat == '1'
    return args


if __name__ == '__main__':
    args = parse_args()
    check(args.log.read_text(), args.repeat, args.binder)
    frames = 16 if args.repeat else 2
    print(f'CP2A_DRIVER_OK cameras=2 frames={frames} returned={frames}' +
          (' binder=1' if args.binder else ''))
