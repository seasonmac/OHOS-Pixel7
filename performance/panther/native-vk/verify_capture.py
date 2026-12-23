"""Require asynchronous capture completion on a thread distinct from drawing."""
from pathlib import Path
import re
import sys
from trace_stats import MARK, SPANS, measure


def verify_threads(trace):
    starts = {key: [] for key in ('capture','allocation','capture_submit','completion','fence_wait','readback')}
    for line in trace.splitlines():
        match = MARK.search(line)
        if not match or match[3]!='B':
            continue
        for key in starts:
            if SPANS[key] in match[5]:
                starts[key].append((match[4], match[1]))
    count=len(starts['capture'])
    if not count or any(len(events)!=count for events in starts.values()):
        raise ValueError('missing or extra capture operations')
    if starts['capture']!=starts['capture_submit'] or starts['capture']!=starts['allocation']:
        raise ValueError('drawing thread changed')
    if starts['completion']!=starts['fence_wait'] or starts['completion']!=starts['readback']:
        raise ValueError('completion thread changed')
    if set(starts['capture']) & set(starts['completion']):
        raise ValueError('blocking readback')
    if len({pid for events in starts.values() for pid,_ in events})!=1:
        raise ValueError('inconsistent service PID')
    return count


def verify_counters(text):
    matches = re.findall(r'asyncCaptures=(\d+) gpuCaptures=(\d+) captureFallback=(\d+).*?captureFailed=(\d+)',text)
    if not matches or any(a!=b or c!='0' or d!='0' for a,b,c,d in matches) or int(matches[-1][0])==0:
        raise ValueError('incomplete capture')
    return int(matches[-1][0])


if __name__=='__main__':
    print('async captures',verify_counters(Path(sys.argv[1]).read_text()))
    for arg in sys.argv[2:]:
        path=Path(arg)
        n=verify_threads(path.read_text(errors='replace'))
        stats=measure(path)
        for key in ('capture','capture_submit','allocation','fence_wait','readback','completion'):
            if len(stats[key])!=n:
                raise ValueError('incomplete span '+key)
        print(path, n, 'verified background readbacks')
