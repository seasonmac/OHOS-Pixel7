"""Measure content sensitivity by strip, in app content coordinates."""
from pathlib import Path
import re
from statistics import median
import sys

from tools.power.check_feedback import require


def measure(text):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    panels = re.findall(r'^panel=(\d+)$', text, re.M)
    require('Auto Adjust Brightness: OFF' in text and 'DeviceBrightness=179' in text
            and 'Display Id=0 State=0 ' in text, 'manual state')
    rows = [line.split('DevProbe: ', 1)[1] for line in text.splitlines()
            if 'DevProbe: ' in line and line.split()[2] == pid]
    require('load status=0' in rows and rows[-1] == 'opt stop 20', 'incomplete scan')
    patterns = [r.split()[-1] for r in rows if r.startswith('opt pattern ')]
    require(patterns in (['mask'], ['strips'], ['edges'], ['bias'], ['rgb'], ['mix'], ['scene']), 'pattern missing or repeated')
    allowed = ('2521','418','96') if patterns in (['rgb'], ['mix'], ['scene']) else ('2521',)
    require(len(panels) == 20 and len(set(panels)) == 1 and panels[0] in allowed, 'panel changed')
    groups = [[] for _ in range(20)]
    last = phase = 0
    for row in rows:
        if not row.startswith('opt light '):
            continue
        _, _, n, ms, stamp, lux = row.split()
        n, ms, stamp, lux = int(n), int(ms), int(stamp), float(lux)
        require(phase <= n < 20 and 0 <= ms <= 2700 and last < stamp and
                0 <= lux <= 160000, 'invalid sensor data')
        phase, last = n, stamp
        if ms >= 1200:
            groups[n].append(lux)
    require(all(len(g) >= 5 for g in groups), 'missing settled phase')
    values = list(map(median, groups))
    dark, white = (values[0], values[-1]), (values[1], values[-2])
    span = min(white)-max(dark)
    require(span > 0 and max(abs(a-b) for a,b in (dark,white)) < span*.1,
            'inconsistent references')
    return patterns[0], [round(x, 3) for x in values]


if __name__ == '__main__':
    for path in sys.argv[1:]:
        kind, data = measure(Path(path).read_text())
        print(path, kind, 'black/white', data[:2], 'white/black', data[18:])
        if kind in ('mix', 'scene'):
            print('mixed', data[2:18])
        elif kind == 'rgb':
            print('R G B mixtures', data[2:6], data[6:10], data[10:14], data[14:18])
        elif kind == 'bias':
            print('regular', data[2:10], 'inverted', data[10:18])
        elif kind in ('strips', 'edges'):
            print('columns', data[2:10], 'rows', data[10:18])
        else:
            for i in range(2, 18, 2):
                print('width_pct', 25 / 2**(((i-2)//2) % 4), 'center/left', data[i:i+2])
