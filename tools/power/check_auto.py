"""Validate panther automatic brightness from a complete run_auto.sh capture."""
from pathlib import Path
import re
import sys


def check(log, cycle):
    def need(ok, reason):
        if not ok:
            raise ValueError(reason)

    rows = [tuple(map(int, row)) for row in re.findall(
        r'^t=(-?\d+) auto=(\d) setting=(\d+) device=(\d+) panel=(\d+)$', log, re.M)]
    need([r[0] for r in rows] == [-1, -1, *range(1, 13), 0], 'incomplete trial')
    need(rows[0][1:] == rows[1][1:] == rows[-1][1:] and rows[0][1] == 0, 'not restored')
    need(all(r[1] == 1 and all(v > 0 for v in r[2:]) for r in rows[2:-1]), 'auto not active')
    need('rc=0' in log.splitlines() and 'enable=1' in log.splitlines(), 'client failed')
    dumps = log.split('DISPLAY POWER MANAGER DUMP:')[1:]
    expected = [(2, 'OFF', False), (2, 'ON', True)]
    if cycle:
        expected.extend([(0, 'ON', False), (2, 'ON', True)])
    expected.append((2, 'OFF', False))
    need(len(dumps) == len(expected), 'missing snapshots')
    for i, (block, (state, mode, als)) in enumerate(zip(dumps, expected)):
        need(f'Display Id=0 State={state} ' in block and f'Auto Adjust Brightness: {mode}\n' in block,
             'display state')
        if i:
            need('Opening sensors:' in block and 'sensorType:GRAVITY ' in block, 'no sensor dump')
            need(block.count('sensorType:AMBIENT LIGHT ') == int(als), 'ALS subscription')
    for r in [rows[2], rows[-2]]:
        need(all(r[j] != rows[0][j] for j in (2, 3, 4)), 'no measured adjustment')
    return [r[2:] for r in (rows[0], rows[2], rows[-2], rows[-1])]


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text(), sys.argv[2] == '--cycle'))
