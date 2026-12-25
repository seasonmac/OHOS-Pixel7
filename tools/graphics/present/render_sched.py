"""Classify renderer scheduling while an SDR swapchain slot is held."""
from bisect import bisect_right
import json
from pathlib import Path
import re
import sys

from .check import need, stats
from .queue_check import inspect, parse_spans


def parse(raw, rs):
    (owner, tid), = re.findall(r'^RSCHED (\d+) (\d+)$', raw, re.M)
    need(int(owner) == rs and raw.count('RSCHED ') == 1, 'renderer changed')
    counts, = re.findall(r'^RCOUNT (\d+) (\d+)$', raw, re.M)
    saved, written = map(int, counts)
    stamps, states = [], []
    for line in raw.splitlines():
        if line.startswith('RWK '):
            _, stamp, who = line.split()
            need(who == tid, 'unexpected wake')
            # A wake can race a running task before it actually schedules out.
            # Only sched_switch can remove the renderer from its CPU.
            state = 'run' if states and states[-1] == 'run' else 'ready'
        elif line.startswith('RSW '):
            _, stamp, prev, reason, nxt = line.split()
            need((prev == tid) != (nxt == tid), 'wrong thread')
            if nxt == tid:
                need(not states or states[-1] == 'ready', 'missing wake or switch out')
                state = 'run'
            else:
                need(not states or states[-1] == 'run', 'missing switch in')
                need(reason in ('R', 'R+', 'S', 'D'), 'unknown sleep state')
                state = 'ready' if reason.startswith('R') else 'sleep'
        else:
            continue
        need(not stamps or int(stamp) >= stamps[-1], 'clock reversed')
        stamps.append(int(stamp))
        states.append(state)
    need(len(states) == saved == written and saved > 0, 'lost scheduler events')
    return int(tid), stamps, states


def split(trace, begin, end):
    _, stamps, states = trace
    need(stamps[0] <= begin < end < stamps[-1], 'scheduler coverage')
    i = bisect_right(stamps, begin) - 1
    totals = dict(run=0, ready=0, sleep=0)
    while begin < end:
        stop = min(end, stamps[i+1])
        totals[states[i]] += stop - begin
        begin = stop
        i += 1
    return totals


def analyze(path):
    report, _, _ = inspect(path)
    raw = (path/'render.log').read_text()
    trace = parse(raw, report['rs'])
    spans = parse_spans(raw)[0][report['queue']]
    waits, holds, other = [], [], []
    for row in report['frames']:
        if row['release_tid'] == trace[0] and row['flush_to_acquire'] is not None:
            holds.append(split(trace, row['flush_time'] + row['flush_to_acquire'], row['release_time']))
        if row['acquire'] <= 10000:
            continue
        if not row['release_in_request']:
            other.append(row)
            continue
        # The old slot may have been submitted before the paced window.
        start = row['request_time']
        end = start + row['delay_to_release']
        release, = [s for s in spans if s.op == 'L' and s.seq == row['seq'] and s.begin == end]
        need(release.tid == trace[0], 'different release thread')
        waits.append(dict(frame=row['frame'], duration=end-start, **split(trace, start, end)))
    need(len(waits)+len(other) == report['slow'], 'unmatched slow request')
    return dict(boot=report['boot'], rs=report['rs'], tid=trace[0], events=len(trace[1]),
                held=holds, waits=waits, other=other)


def summary(rows):
    total = sum(sum(row[k] for k in ('run','ready','sleep')) for row in rows)
    return {k: dict(**stats([r[k] for r in rows]), pct=round(100*sum(r[k] for r in rows)/total, 2))
            for k in ('run','ready','sleep')} if rows else {}


if __name__ == '__main__':
    root = Path(sys.argv[1])
    runs = {name: analyze(root/name) for name in ('1-swipe-37','2-swipe-64','3-swipe-64','4-swipe-37')}
    need(len({(r['boot'], r['rs'], r['tid']) for r in runs.values()}) == 1, 'identity changed')
    groups = {fmt: {key: summary([r for name, run in runs.items() if name.endswith(fmt) for r in run[key]])
                    for key in ('held', 'waits')} for fmt in ('37', '64')}
    print(json.dumps(dict(groups=groups, runs=runs), indent=2))
