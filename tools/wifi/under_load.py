"""Compare gateway samples against a completed DevProbe rendering window."""
import math
from pathlib import Path
import re
from statistics import median
import sys


def check(wifi, render):
    pid, = re.findall(r'^pid=(\d+)$', wifi, re.M)
    if re.findall(r'^pid=(\d+)$', render, re.M) != [pid]:
        raise ValueError('different process')
    times = [float(t) for t in re.findall(r'^sample \d+ ([0-9.]+) ', render, re.M)]
    if not times or 'presented=18000 period=' not in render or '\nDONE\n' not in render:
        raise ValueError('missing workload')
    rows = [s.split() for s in wifi.splitlines() if s.startswith('probe ')]
    if len(rows) != 120 or not wifi.endswith('DONE\n'):
        raise ValueError('missing network samples')
    replies, carriers = [], set()
    last = None
    for i, (_, index, t, state, counter, reply) in enumerate(rows, 1):
        stamp = float(t)
        if int(index) != i or not times[0] <= stamp < times[-1] or (last and not 0 < stamp-last < 4):
            raise ValueError('sampling outside workload')
        last = stamp
        if state != 'up':
            raise ValueError('link down')
        carriers.add(int(counter))
        if reply != 'timeout':
            if not re.fullmatch(r'\d+(?:\.\d+)?',reply):
                raise ValueError('invalid delay')
            replies.append(float(reply))
    if len(carriers) != 1:
        raise ValueError('carrier changed')
    return dict(replies=len(replies), timeouts=120-len(replies),
                duration_s=round(last-float(rows[0][2]),2),
                median_ms=median(replies) if replies else None,
                p95_ms=sorted(replies)[math.ceil(.95*len(replies))-1] if replies else None,
                max_ms=max(replies, default=None))


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text(), Path(sys.argv[2]).read_text()))
