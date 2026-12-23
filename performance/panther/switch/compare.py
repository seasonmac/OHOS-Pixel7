"""Compare 4 round trips recorded by the switch benchmark on Panther."""
import math
from pathlib import Path
import re
import statistics
import sys


def report(path):
    lines = path.read_text().splitlines()
    frames = sorted(int(line) / 1e6 for line in lines if line.isdigit() and int(line))
    starts = [float(line.split()[0]) * 1000 for line in lines if re.match(r'^\d+\.\d+ ', line)]
    windows = [[t for t in frames if start <= t < start + 800] for start in starts]
    if len(windows) != 8 or not all(windows):
        raise ValueError(f'{path}: missing switch or compositor sample')
    gaps = sorted(b - a for window in windows for a, b in zip(window, window[1:]))
    first = statistics.median(window[0] - start for start, window in zip(starts, windows))
    print(f'{path} frames={sum(map(len, windows))} first_median_ms={first:.1f} '
          f'gap_p95_ms={gaps[math.ceil(.95 * len(gaps)) - 1]:.1f} '
          f'gap_max_ms={max(gaps):.1f} over_50ms={sum(t > 50 for t in gaps)}/{len(gaps)}')


if __name__ == '__main__':
    for name in sys.argv[1:]:
        report(Path(name))
