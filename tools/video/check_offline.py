"""Confirm the player's timer stops when the local clip server never returns."""
from pathlib import Path
import re
import sys


def check(raw):
    if '\nDONE\n' not in raw or 'SuspendDevice is called' not in raw:
        raise ValueError('incomplete playback')
    if re.findall(r'^closed offset=(\d+)$', raw, re.M) != ['655360']:
        raise ValueError('unexpected bytes served')
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    # Only the final history is ordered. Earlier polling repeats the last position.
    history = raw.split('sample=6\n')[-1]
    entries = re.findall(r'^\S+\s+\S+\s+'+pid+r'\s+\d+ .*LocalIJK (state|position)=(\d+)', history, re.M)
    states = [v for k,v in entries if k == 'state']
    if states != ['0','1','2','5'] or entries[-1] != ('state','5'):
        raise ValueError('expected terminal error with no later progress')
    last = [int(v) for k,v in entries if k == 'position'][-1]
    if not 0 < last < 10000:
        raise ValueError('incorrect final position')
    ticks = [sum(map(int, line.split()[1:9])) for line in raw.splitlines() if line.endswith('MFC-0')]
    if len(ticks) != 6 or ticks[0] >= ticks[1] or len(set(ticks[-3:])) != 1:
        raise ValueError('expected stalled decoder')
    return last


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text()))
