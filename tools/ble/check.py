"""Validate aggregate DevProbe results, without capturing any peripheral identities."""
from pathlib import Path
import re
import sys


def check(raw):
    lines = re.findall(r'^\S+ \S+ +(\d+) +\d+ \w \S+/DevProbe: BLE (.*)$', raw, re.M)
    if len(lines) != 5 or len({pid for pid, _ in lines}) != 1:
        raise ValueError('expected one process and one scan sequence')
    if lines[0][1] not in ('initial permission=-1', 'initial permission=0') or lines[-1][1] != 'done':
        raise ValueError('missing permission check or cleanup')
    results = []
    for i, (_, line) in enumerate(lines[1:-1], 1):
        match = re.fullmatch(r'round=(\d+) state=(\d+) ms=(\d+) reports=(\d+) valid=(\d+) late=(\d+)', line)
        if not match:
            raise ValueError('invalid scan record')
        n, state, elapsed, reports, valid, late = map(int, match.groups())
        if n != i or state not in (2, 5) or not 4900 <= elapsed <= 6500 or not 0 < valid <= reports or late:
            raise ValueError('missing valid broadcasts or invalid start/stop')
        results.append(valid)
    return results


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text()))
