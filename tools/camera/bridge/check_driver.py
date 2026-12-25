"""Require the complete CP2A HWL lifecycle AND the matching HDF IPC calls."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hwl import check as check_hwl


def check_events(text, repeat=False):
    rows = iter(row for row in text.splitlines() if row.startswith((
        'driver_', 'DRIVER_', 'dispatch=', 'source=', 'bridge ', 'VDI_OK', 'repeat_',
        'hwl session ', 'hwl device released ', 'hwl configure', 'hwl request ', 'hwl frame ', 'hwl exit=')))

    def expect(pattern):
        row = next(rows, '')
        found = re.fullmatch(pattern, row)
        if not found:
            raise ValueError(f'expected {pattern}, got {row!r}')
        return found

    expect('driver_source=cp2a')
    expect('driver_bind=0')
    expect('dispatch=2 rc=0')
    last = 0
    for camera in range(2):
        hdi = f'lcam00{camera + 1}'
        expect('dispatch=3 rc=0')
        expect(f'hwl session begin id={camera}')
        expect(f'hwl session id={camera} rc=0 valid=1')
        expect('dispatch=4 rc=0')
        for command in [1, 1, 2]:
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
            for _ in range(count):
                expect(f'hwl request id={camera} rc=0 accepted=1')
                stamp = expect(f'hwl frame id={camera} count=1 timestamp_ns=([1-9][0-9]*) ready=1 error=0 flush=0')[1]
                if not last < int(stamp) < 2**63:
                    raise ValueError('invalid CP2A shutter')
                last = int(stamp)
                expect(f'bridge transfer={camera} rc=0')
                total += 1
                if repeat:
                    expect(f'driver_cp2a_frame={camera} index={total} timestamp_ns={stamp} returned=1')
            if repeat:
                if total < 8:
                    expect('driver_command=9 rc=0')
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
    expect('DRIVER_OK cameras=2 released=1')
    expect('driver_config_rc=0 worker_ok=1')
    expect('hwl exit=0')
    if next(rows, None) is not None:
        raise ValueError('unexpected extra driver or HWL event')


def check(text, repeat=False):
    check_hwl(text, config=True, lwis=True, binder=True, mali=True, janeiro=True, gxp=True, cl=True,
              metadata=True, session=True, mapper=True, configure=True, frame=True, burst=repeat)
    check_events(text, repeat)


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3) or len(sys.argv) == 3 and sys.argv[2] not in ('0', '1'):
        raise SystemExit('usage: check_driver.py LOG [0|1]')
    repeat = sys.argv[2:] == ['1']
    check(Path(sys.argv[1]).read_text(), repeat)
    frames = 16 if repeat else 2
    print(f'CP2A_DRIVER_OK cameras=2 frames={frames} returned={frames}')
