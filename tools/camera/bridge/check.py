"""Correlate successful VDI calls with CP2A session creation and teardown."""
from pathlib import Path
import sys
import re


def check(text, stream=False, preview=False):
    if preview not in (0, 1, 8) or 'source=synthetic' in text.splitlines():
        raise ValueError('invalid preview mode or synthetic input')
    if preview and not stream:
        raise ValueError('preview requires configured streams')
    last_timestamp = 0
    rows = [s for s in text.splitlines() if s.startswith(
        ('bridge ', 'hwl configure', 'hwl session ', 'hwl device released ', 'VDI_OK ', 'callbacks=', 'hwl frame ', 'hwl request '))]
    expected = []
    for i in (0, 1):
        expected.extend([f'hwl session begin id={i}', f'hwl session id={i} rc=0 valid=1',
                         f'bridge open={i} rc=0 valid=1'])
        if stream:
            matches = [row for row in rows if row.startswith(f'hwl configured id={i} ')]
            result = re.fullmatch(f'hwl configured id={i} stream=0 format=35 max=([1-8]) '
                                  'producer=[0-9]+ consumer=[0-9]+', matches[0]) if len(matches) == 1 else None
            if not result:
                raise ValueError('missing verified HAL configuration')
            expected.extend([f'hwl configure begin id={i} stream=0 format=35 size=640x480',
                             f'hwl configure id={i} rc=0 single=1', matches[0]])
            if preview:
                frames = [row for row in rows if row.startswith(f'hwl frame id={i} ')]
                if len(frames) != preview:
                    raise ValueError('unexpected frame count')
                for row in frames:
                    frame = re.fullmatch(f'hwl frame id={i} count=1 timestamp_ns=([1-9][0-9]*) '
                                         'ready=1 error=0 flush=0', row)
                    if not frame or not last_timestamp < int(frame[1]) < 2**63:
                        raise ValueError('missing frame or invalid timestamp')
                    last_timestamp = int(frame[1])
                    expected.extend([f'hwl request id={i} rc=0 accepted=1', row,
                                     f'bridge transfer={i} rc=0',
                                     f'bridge queued={i} count=1 timestamp_ns={last_timestamp} returned=1'])
            expected.append(f'bridge configured={i} stream=1 size=640x480 max={result[1]} released=1')
        expected.extend([f'hwl session released id={i}',
                         f'hwl device released id={i} result=0',
                         f'bridge close={i} rc=0 duplicate=-1 again=-5'])
    expected.extend(['bridge worker_reaped=1', 'callbacks=replaced released=2 unsolicited=0',
                     'VDI_OK version=1 cameras=2 closed=1'])
    if rows != expected:
        raise ValueError(f'invalid session lifecycle: {rows!r}')


if __name__ == '__main__':
    if (not 2 <= len(sys.argv) <= 4 or any(x not in ('0', '1') for x in sys.argv[2:3]) or
            any(x not in ('0', '1', '8') for x in sys.argv[3:])):
        sys.exit('usage: check.py LOG [STREAM [FRAME_COUNT]]')
    check(Path(sys.argv[1]).read_text(), *map(int, sys.argv[2:]))
