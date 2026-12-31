"""Validate a single stationary verify-sensors.cpp run, including every return code."""
from collections import defaultdict
import math
from pathlib import Path
import statistics
import sys

REQUIRED = {1, 2, 257, 6}


def analyze(text):
    if 'sensor_test' in text:
        raise ValueError('simulated input')
    inventory = set()
    active = set()
    stopped = set()
    samples = defaultdict(list)
    for number, line in enumerate(text.splitlines(), 1):
        fields = line.split()
        if not fields or fields[0] not in ('sensor', 'activate', 'stop', 'sample'):
            continue
        if len(fields) < 3:
            raise ValueError(f'incomplete record at line {number}')
        op, sensor, *args = fields
        kind = int(sensor)
        if op == 'sensor':
            inventory.add(kind)
            continue
        if kind not in REQUIRED:
            raise ValueError(f'unexpected channel {kind}')
        if op == 'activate':
            if args != ['0'] or kind in active or kind in stopped or kind not in inventory:
                raise ValueError(f'invalid activation at line {number}: {line}')
            active.add(kind)
        elif op == 'stop':
            if args != ['0', '0'] or kind not in active:
                raise ValueError(f'invalid stop at line {number}: {line}')
            active.remove(kind)
            stopped.add(kind)
        else:
            # The first callback may arrive before ActivateSensor returns.
            stamp = int(args[0])
            values = tuple(map(float, args[1:]))
            rows = samples[kind]
            if kind not in inventory or kind in stopped or len(values) != 3 or not all(map(math.isfinite, values)):
                raise ValueError(f'invalid sample at line {number}')
            if stamp <= 0 or (rows and rows[-1][0] >= stamp):
                raise ValueError(f'non-increasing timestamp at line {number}')
            rows.append((stamp, values))
    if stopped != REQUIRED or set(samples) != REQUIRED:
        raise ValueError('incomplete sensor lifecycle or samples')
    results = {}
    for kind, rows in sorted(samples.items()):
        if len(rows) <= 10 or len({v for _, v in rows}) <= 1:
            raise ValueError(f'insufficient or static samples for {kind}')
        norms = [math.hypot(*v) for _, v in rows]
        mean = statistics.mean(norms)
        if not math.isfinite(mean) or (kind in (1, 257) and not 8.8 < mean < 10.8):
            raise ValueError(f'unexpected mean magnitude for {kind}: {mean}')
        gaps = [(b[0]-a[0])/1e6 for a, b in zip(rows, rows[1:])]
        results[kind] = (len(rows), mean, statistics.median(gaps), max(gaps))
    return results


if __name__ == '__main__':
    try:
        report = analyze(Path(sys.argv[1]).read_text())
    except ValueError as exc:
        raise SystemExit(str(exc))
    print('sensor count mean_norm median_gap_ms max_gap_ms')
    for kind, (count, mean, median, maximum) in report.items():
        print(kind, count, round(mean, 5), round(median, 3), round(maximum, 3))
    print('PASS')
