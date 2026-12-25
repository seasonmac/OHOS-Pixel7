"""Correlate successful VDI calls with CP2A session creation and teardown."""
from pathlib import Path
import sys
import re


def check(text, stream=False):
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
                             f'hwl configure id={i} rc=0 single=1', matches[0],
                             f'bridge configured={i} stream=1 size=640x480 max={result[1]} released=1'])
        expected.extend([f'hwl session released id={i}',
                         f'hwl device released id={i} result=0',
                         f'bridge close={i} rc=0 duplicate=-1 again=-5'])
    expected.extend(['bridge worker_reaped=1', 'callbacks=replaced released=2 unsolicited=0',
                     'VDI_OK version=1 cameras=2 closed=1'])
    if rows != expected:
        raise ValueError(f'invalid session lifecycle: {rows!r}')


if __name__ == '__main__':
    check(Path(sys.argv[1]).read_text(), sys.argv[2:] == ['1'])
