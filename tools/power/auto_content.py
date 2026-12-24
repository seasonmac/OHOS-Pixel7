"""Pair DisplayPowerMgr samples with foreground optical events on the same device."""
from datetime import datetime
from math import isfinite
from pathlib import Path
import re
import sys

from tools.power.check_feedback import require


def timestamp(value):
    return datetime.strptime('2000-' + value, '%Y-%m-%d %H:%M:%S.%f')


def paired(log, expected=None):
    pid, = re.findall(r'^pid=(\d+)$', log, re.M)
    require('OverrideBrightness' not in log and 'enable=1\n' in log and 'Auto Adjust Brightness: OFF\n' in log and
            'DeviceBrightness=179\n' in log and 'SuspendDevice is called' in log and
            'sensorType:GRAVITY ' in log and 'sensorType:AMBIENT LIGHT ' not in log and
            'sensorType:PROXIMITY ' not in log, 'cleanup')
    samples = re.findall(r'^sample=(.+)\nt=(-?\d+) auto=(\d) setting=(\d+) device=(\d+) panel=(\d+)$',
                         log, re.M)
    require([int(s[1]) for s in samples] == [-1, *range(1, 13), 0], 'missing samples')
    require(samples[0][2:] == samples[-1][2:] == ('0', '179', '179', '2521'), 'restore')
    events = []
    for line in log.splitlines():
        if 'DevProbe: ' not in line or line.split()[2] != pid:
            continue
        msg = line.split('DevProbe: ')[1]
        if msg.startswith('opt light '):
            _, _, phase, elapsed, stamp, lux = msg.split()
            events.append((timestamp(line[:18]), int(phase), int(elapsed), int(stamp), float(lux)))
        if msg == 'opt stop 4':
            break
    else:
        raise ValueError('incomplete page')
    require(set(e[1] for e in events) == set(range(4)), 'missing phase')
    require(all(0 <= e[2] < 4200 and isfinite(e[4]) and 0 <= e[4] <= 160000 for e in events),
            'invalid optical data')
    require(all(a[0] < b[0] and a[1] <= b[1] and a[3] < b[3]
                for a, b in zip(events, events[1:])), 'invalid order')
    rows = []
    previous = timestamp(samples[0][0])
    first = min(events, key=lambda e: abs(e[0]-previous))
    require(abs((first[0]-previous).total_seconds()) <= 0.2 and first[1] in (0, 1),
            'activation outside first black/white pair')
    require(expected is None or first[1] == expected, 'wrong initial background')
    for when, index, auto, setting, device, panel in samples[1:-1]:
        current = timestamp(when)
        require(0.8 < (current-previous).total_seconds() < 1.6, 'sample interval')
        previous = current
        require(auto == '1' and 0 < int(device) <= 255 and 0 < int(setting) <= 255 and int(panel) > 0, 'inactive')
        nearest = min(events, key=lambda e: abs(e[0]-current))
        if abs((nearest[0]-current).total_seconds()) > 0.2:
            require(current > events[-1][0], 'gap in sensor stream')
            continue
        rows.append((int(index), nearest[1], nearest[2], round(nearest[4], 3),
                     int(setting), int(device), int(panel)))
    require(len(rows) >= 10 and len(set(r[1] for r in rows)) >= 3, 'insufficient overlap')
    return rows


if __name__ == '__main__':
    for path in sys.argv[1:]:
        print(path, 'second phase phase_ms lux setting device panel')
        for sample in paired(Path(path).read_text()):
            print(*sample)
