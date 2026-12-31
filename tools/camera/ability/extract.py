"""Extract only validated static Pixel 7 HWL outputs, never runtime logs."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hwl import check_metadata


def extract(log):
    lines = log.splitlines()
    markers = ['hwl create returned nonnull=1', 'hwl ids rc=0 count=2', 'hwl exit=0']
    if any(lines.count(m) != 1 for m in markers) or any(
            line.startswith(('hwl abort', 'libc: Fatal')) for line in lines):
        raise ValueError('require one successful HWL factory run')
    begin, ids, end = (lines.index(m) for m in markers)
    if not begin < ids < end:
        raise ValueError('bad HWL lifecycle')
    block = lines[ids:end]
    check_metadata(block, [0, 1],
                   session=any(r.startswith('hwl session ') for r in block),
                   configure=any(r.startswith('hwl configure ') for r in block),
                   frame=any(r.startswith('hwl frame ') for r in block))
    rows = []
    for line in block:
        if line.startswith('hwl metadata '):
            camera, facing, angle, left, top, width, height, _, count = map(int, re.findall(r'\d+', line))
            if max(left+width, top+height) > 65535:
                raise ValueError('invalid array bounds')
            rows.append((camera, facing, angle, left, top, width, height, count))
        elif line.startswith('hwl output '):
            _, fmt, width, height = map(int, re.findall(r'-?\d+', line))
            if not -2**31 <= fmt < 2**31 or max(width, height) > 65535:
                raise ValueError('invalid stream')
            rows.append((fmt, width, height))
    return ''.join(' '.join(map(str, row))+'\n' for row in rows)


if __name__ == '__main__':
    Path(sys.argv[2]).write_text(extract(Path(sys.argv[1]).read_text()))
