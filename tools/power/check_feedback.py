"""Measure display-dependent ALS bias without requiring an arbitrary effect size."""
from math import isfinite
from pathlib import Path
import re
from statistics import median
import sys


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def optical(log):
    pid, = re.findall(r'^pid=(\d+)$', log, re.M)
    panel = [int(n) for n in re.findall(r'^\d+$', log, re.M)]
    require(len(panel) == 4 and len(set(panel)) == 1 and panel[0] > 0, 'panel not stable')
    rows = [line.split('DevProbe: ', 1)[1] for line in log.splitlines()
            if 'DevProbe: ' in line and line.split()[2] == pid]
    require('load status=0' in rows and rows[-1] == 'opt stop 4', 'incomplete page')
    require('Restore brightness' in log and 'sensorType:GRAVITY ' in log and
            'sensorType:AMBIENT LIGHT ' not in log and 'sensorType:PROXIMITY ' not in log, 'cleanup')
    phases = [[], [], [], []]
    last, proximity, total, phase = 0, [], 0, 0
    for row in rows[1:-1]:
        fields = row.split()
        if fields[:2] == ['opt', 'proximity']:
            distance = float(fields[3])
            require(int(fields[2]) > 0 and 0 <= distance <= 5, 'invalid proximity')
            proximity.append(distance)
            continue
        require(fields[:2] == ['opt', 'light'], row)
        i, elapsed, stamp = map(int, fields[2:5])
        lux = float(fields[5])
        require(phase <= i <= 3 and 0 <= elapsed < 4200 and stamp > last and isfinite(lux)
                and 0 <= lux <= 160000, 'invalid light event')
        last, phase = stamp, i
        total += 1
        if elapsed >= 2000:
            phases[i].append(lux)
    require(proximity and min(map(len, phases)) >= 10, 'insufficient stable data')
    return panel[0], total, proximity, [round(median(values), 3) for values in phases]


def sweep(log):
    require('activate 5 0' in log and 'unsubscribe 5 0' in log and 'rc=0' in log and
            'Restore brightness' in log, 'incomplete sweep')
    require(re.findall(r'^DeviceBrightness=(\d+)$', log, re.M) == ['179', '179'] and
            log.count('Auto Adjust Brightness: OFF') == 2, 'manual state')
    groups = []
    last = 0
    for line in log.splitlines():
        if line.startswith('step='):
            groups.append((int(line[5:]), []))
        if line.startswith('als '):
            _, t, p, value = line.split()
            require(int(t) > last and int(p) > 0 and 0 <= float(value) <= 160000, 'invalid sample')
            last = int(t)
            groups[-1][1].append((last, int(p), float(value)))
    require([b for b, _ in groups] == [179, 30, 7, 179, 7, 30, 179], 'wrong steps')
    result = []
    for level, rows in groups:
        expected = {179: 2521, 30: 418, 7: 96}[level]
        stable = [lux for t, p, lux in rows if p == expected and t - rows[0][0] >= 1800000000]
        require(len(stable) >= 6, 'too few settled samples')
        result.append((level, round(median(stable), 3)))
    return result


if __name__ == '__main__':
    for path in sys.argv[1:]:
        text = Path(path).read_text()
        print(path, sweep(text) if 'step=' in text else optical(text))
