"""Verify the ordered DMS, WMS, DevProbe and ArkWeb rotation evidence."""
import re
import sys
from pathlib import Path


def check(raw):
    def values(pattern):
        return re.findall(pattern, raw, re.M)

    pid, = values(r'^PID (\d+)$')
    if values(r'^Rotation: (\d+)$') != list('012300') or raw.count('\nDESKTOP\n') != 1 or '\nDONE\n' not in raw:
        raise ValueError('incomplete rotation or desktop cycle')
    portrait = ('1080', '2400')
    landscape = tuple(reversed(portrait))
    expected = [portrait, landscape, portrait, landscape, portrait, portrait]
    if values(r'^DisplayRect: \[ 0, 0, (\d+), (\d+) \]$') != expected:
        raise ValueError('logical display size')
    windows = values(r'^devprobe0 +0 +(\d+) +(\d+) .*?\[ +0 +0 +(\d+) +(\d+) +\]\nFocus window: (\d+) *$')
    if [(w,h) for p,i,w,h,f in windows if p == pid and i == f] != expected:
        raise ValueError('focused window size')
    if 'Operation canceled' in raw or 'FAIL' in raw or 'error' in raw:
        raise ValueError('input cancelled or application failure')
    records = values(r'^\S+ \S+ +(\d+) +\d+ I \S+/DevProbe: (.*)$')
    if not records or any(p != pid for p, _ in records):
        raise ValueError('process changed')
    api = ('webgl', 'webgl2')
    wanted = [f'DevProbeGL {a} PASS 8x64x64 Mali-G710' for a in api]
    for n, mode in enumerate((2, 3, 4, 1, None), 1):
        if mode:
            wanted.append(f'requested orientation={mode}')
        wanted.append(f'tap={n}')
        wanted.extend(f'DevProbeGL resume {n} tap {n} {a} PASS' for a in api)
    if [msg for _, msg in records if not msg.startswith('area ')] != wanted:
        raise ValueError('lost click, reloaded page or missing WebGL readback')
    return pid


if __name__ == '__main__':
    for name in sys.argv[1:]:
        print(name, check(Path(name).read_text()), '5 taps and 10 WebGL resume checks passed')
