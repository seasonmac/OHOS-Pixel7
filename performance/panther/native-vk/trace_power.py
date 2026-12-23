"""Compare RS waits with connector property ioctls on Panther (arm64, boot clock)."""
from collections import defaultdict
from pathlib import Path
import re
import sys
from trace_stats import MARK

IO = re.compile(r'-(\d+)\s+.*? (\d+\.\d+): sys_(enter|exit): NR 29 (.*)')
POWER = re.compile(r'\[UL_POWER\]Screen_0 SetPowerStatus (0|3)\|')


def ioctls(lines):
    pending = {}
    for line in lines:
        match = IO.search(line)
        if not match:
            continue
        tid, t, kind, value = match.groups()
        if kind == 'enter':
            cmd = int(value.split(',')[1], 16) & 0xffffffff
            pending[tid] = float(t), cmd
        elif tid in pending:
            start, cmd = pending.pop(tid)
            if cmd in (0xc01064ab, 0xc03864bc):
                yield start, float(t), cmd, int(value.split()[-1])


def intervals(lines):
    stacks = defaultdict(list)
    for line in lines:
        m = MARK.search(line)
        if not m:
            continue
        tid, t, kind, pid, label = m.groups()
        stack = stacks[pid, tid]
        if kind == 'B':
            stack.append((float(t), label))
        elif stack:
            start, name = stack.pop()
            yield start, float(t), pid, name


def report(trace, raw):
    with trace.open(errors='replace') as f:
        spans = list(intervals(f))
    with raw.open(errors='replace') as f:
        calls = list(ioctls(f))
    print('start_s status power_ms property_ms atomic_calls max_commit_ms max_wait_ms deferred')
    for a, b, pid, label in sorted(spans):
        m = POWER.search(label)
        if not m:
            continue
        relevant = [(x,y,cmd,rc) for x,y,cmd,rc in calls if a <= x < b]
        props = [(y-x)*1000 for x,y,cmd,rc in relevant if cmd==0xc01064ab and rc==0]
        if not props:
            raise ValueError('no successful connector property ioctl during '+label)
        same = [(x,y,l) for x,y,p,l in spans if p==pid and x<b and y>a]
        def longest(key):
            return max(((y-x)*1000 for x,y,l in same if key in l), default=0)
        print(a,m[1],round((b-a)*1000,2),round(max(props),2),
              sum(cmd==0xc03864bc for x,y,cmd,rc in relevant),
              round(longest('CommitAndGetReleaseFence'),2),
              round(longest('PantherVK screen buffer release wait'),2),
              sum('PantherVK panel powering off' in l for x,y,l in same))


if __name__ == '__main__':
    report(Path(sys.argv[1]), Path(sys.argv[2]))
