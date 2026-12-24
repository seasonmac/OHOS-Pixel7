"""Compare USF light fields over the same settled intervals as the ArkTS page."""
from math import isfinite
from pathlib import Path
import re
from statistics import median
import sys

from tools.power.check_feedback import optical, require


def compare(log):
    panel, _, _, lux = optical(log)
    require('SuspendDevice is called' in log and 'panel=2521\n' in log and
            log.count('DeviceBrightness=179\n') == 2 and
            log.count('Auto Adjust Brightness: OFF\n') == 2 and
            re.findall(r'Display Id=0 State=(\d+) .* Brightness=179$', log, re.M) == ['2', '0'],
            'brightness not restored')
    pid, = re.findall(r'^pid=(\d+)$', log, re.M)
    windows = [[] for _ in range(4)]
    hap = {}
    for line in log.splitlines():
        if 'DevProbe: opt light ' in line and line.split()[2] == pid:
            phase, elapsed, stamp, value = line.split('opt light ')[1].split()
            if int(elapsed) >= 2000:
                windows[int(phase)].append(int(stamp))
                hap[int(stamp)] = float(value)
    results = {}
    for sensor, width in ((9, 15), (48, 16)):
        require(f'start {sensor} 0\n' in log and f'stop {sensor} 0\n' in log, 'USF activation')
        count, = re.findall(rf'^count {sensor} (\d+)$', log, re.M)
        rows = {}
        for line in log.splitlines():
            if not line.startswith(f'sample {sensor} '):
                continue
            _, _, index, stamp, length, *fields = line.split()
            stamp = int(stamp)
            values = list(map(float, fields))
            require(int(length) == len(values) == width and int(index) == len(rows) and
                    stamp > (next(reversed(rows)) if rows else 0) and
                    all(isfinite(v) for v in values[:3]), 'invalid USF record')
            rows[stamp] = values
        require(len(rows) == int(count), 'lost USF samples')
        if sensor == 9:
            require(all(t in rows and abs(rows[t][0]-v) <= 0.001 for t, v in hap.items()),
                    'USF 9 and HAP do not match')
        results[sensor] = []
        for window in windows:
            stable = [v for t, v in rows.items() if window[0] <= t <= window[-1]]
            require(len(stable) >= (10 if sensor == 9 else 1), 'missing settled data')
            results[sensor].append((len(stable), *[round(median(col), 3) for col in zip(*stable)]))
    return panel, lux, results


if __name__ == '__main__':
    for path in sys.argv[1:]:
        panel, lux, fields = compare(Path(path).read_text())
        print(path, panel, lux)
        for group, rows in fields.items():
            print(group, [row[:4] for row in rows])
