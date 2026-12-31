"""Validate two explicitly requested foreground capture cycles from summary logs."""
import json
from pathlib import Path
import re
import sys


def check(text):
    rows = re.findall(r'^\S+ \S+ +(\d+) +\d+ \w \S+/DevProbe: MIC (.*)$', text, re.M)
    if len({pid for pid,_ in rows}) != 1:
        raise ValueError('expected one test PID')
    messages = [m for _,m in rows]
    while messages and messages[0] == 'permission=-1':
        messages.pop(0)
    results = []
    for run in (1,2):
        if not messages or messages.pop(0) != 'permission=0':
            raise ValueError('missing permission check')
        while messages and messages[0] == 'permission=0':
            messages.pop(0)
        if len(messages) < 2 or messages.pop(0) != f'start={run}':
            raise ValueError('missing start')
        match = re.fullmatch(r'done id=(\d+) ms=(\d+) calls=(\d+) frames=(\d+) varying=(\d+) peak=(\d+) bad=(\d+)',
                             messages.pop(0))
        if not match:
            raise ValueError('capture failed or incomplete')
        idx,ms,calls,frames,varying,peak,bad = map(int, match.groups())
        if (idx != run or not 2900 <= ms <= 3500 or not 0 < varying <= calls <= frames
                or bad or not 0 < peak <= 32768 or abs(frames-48*ms) > 0.1*48*ms):
            raise ValueError('duration, frame count, format or signal')
        results.append(dict(ms=ms, calls=calls, frames=frames, varying=varying, peak=peak))
    if messages:
        raise ValueError('unexpected additional activity')
    return results


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]).read_text())))
