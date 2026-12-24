"""Verify one deliberate backward seek in the disposable loopback HAP."""
from pathlib import Path
import re
import sys


def check(raw):
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    if '\nsample=9\n' not in raw or '\nDONE\n' not in raw:
        raise ValueError('incomplete capture')
    history = '\n'.join(line for line in raw.split('\nsample=9\n')[-1].splitlines()
                        if re.match(r'^\S+\s+\S+\s+'+pid+r'\s+', line))
    before, after = history.split('LocalIJK seek=2000')
    if 'IjkPlayer onSeekComplete' not in after or 'LocalIJK state=5' in history:
        raise ValueError('seek failed')
    positions = [int(v) for v in re.findall(r'LocalIJK position=(\d+) total=24000', after)]
    if (not positions or not 11000 <= positions[0] < 13000 or len(positions) < 20 or
            not 1900 <= positions[1] <= 3600 or not 23000 <= positions[-1] <= 24000 or
            positions[1:] != sorted(positions[1:]) or 'LocalIJK state=4' not in after or
            'LocalIJK state=2' not in before):
        raise ValueError('unexpected seek progress')
    return positions[0], positions[1], positions[-1]


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text()))
