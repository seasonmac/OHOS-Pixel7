"""Verify system EGL direct presentation and both resize handoff points."""
from pathlib import Path
import re
import sys


def verify(report):
    cases = [mode + ' full' + api for mode in ('regular', 'resize', 'late') for api in ('', ' es2')]
    blocks = report.split('test=')[1:]
    if len(blocks) != len(cases):
        raise ValueError('incomplete test matrix')
    total = 0
    for case, block in zip(cases, blocks):
        lines = block.splitlines()
        if lines[0] != case or lines[-1] != 'rc=0':
            raise ValueError(case)
        for marker in ('renderer=Mali-G710', 'EGLImage verified', 'verified 32 windows'):
            if lines.count(marker) != 1:
                raise ValueError(case+' missing '+marker)
        counts = re.findall(r'^direct=(\d+) fenced=(\d+) blits=(\d+)$', block, re.M)
        resize = not case.startswith('regular')
        expected = ('24', '24', '8') if resize else ('32', '32', '0')
        if counts != [expected]:
            raise ValueError(case+' wrong queue or copy counts')
        total += int(expected[0])
        if resize:
            for i in range(32):
                size = '2400x1080' if ((i+1)//4)%2 else '1080x2400'
                if lines.count(f'frame={i} buffer={size} surface={size} expected={size}') != 1:
                    raise ValueError(f'{case} incorrect dimensions for frame {i}')
    return total


if __name__ == '__main__':
    print('direct fenced frames',verify(Path(sys.argv[1]).read_text()))
