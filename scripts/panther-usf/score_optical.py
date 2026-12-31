"""Check one public SDK optical subscription, including actual scalar samples."""
import math
from pathlib import Path
import sys


def check(text):
    lines = text.splitlines()
    result = {}
    for kind, width, maximum in [(5, 3, 160000), (12, 1, 5)]:
        for op in ('activate', 'unsubscribe'):
            if [s for s in lines if s.startswith(f'{op} {kind} ')] != [f'{op} {kind} 0']:
                raise ValueError(f'{op} {kind}')
        last = 0
        values = []
        for line in lines:
            if line.startswith(f'sample {kind} '):
                _, _, t, n, value = line.split()
                value = float(value)
                if int(t) <= last or int(n) != width or not math.isfinite(value) or not 0 <= value <= maximum:
                    raise ValueError(line)
                last = int(t)
                values.append(value)
        if kind == 5 and len(values) < 20:
            raise ValueError(f"insufficient continuous ALS samples: {len(values)}")
        if not values:
            raise ValueError(f'no sample {kind}')
        result[kind] = (len(values), min(values), max(values))
    if lines[-1] != 'rc=0':
        raise ValueError('process failed')
    return result


if __name__ == '__main__':
    for name in sys.argv[1:]:
        print(name, check(Path(name).read_text()))
