"""Run as python3 -m tools.graphics.present.submit_check RESULT_DIR."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from ..composer_trace import calls, timeline, inspect_gap
from .check import need, stats
from .pacing import check_run, panel_intervals


def classify(data, prev, cur, pulse):
    a, b = prev['request'], cur['request']
    need(a and b and a['sender'] == b['sender'], 'missing composer transaction')
    details = inspect_gap(data, a['send'], b['send'], pulse)
    details.update(send=b['send']-pulse, receive=b['recv']-pulse, atomic=cur['begin']-pulse)
    if b['send'] > pulse:
        details['side'] = 'sender'
    elif b['recv'] > pulse:
        details['side'] = 'dispatch'
        if b['wake'] is not None and b['wake'] <= pulse < b['run']:
            details.update(ready=b['wake']-pulse, scheduled=b['run']-pulse)
    elif cur['begin'] <= pulse:
        details['side'] = 'atomic'
    else:
        nap = cur['sleep']
        if nap and nap['begin'] <= pulse < nap['end']:
            details['side'] = 'sleep'
            if nap['wake'] is not None and nap['wake'] <= pulse < nap['run']:
                details.update(ready=nap['wake']-pulse, scheduled=nap['run']-pulse)
        else:
            details['side'] = 'setup'
    return details


def scheduling(raw):
    events = {}
    for line in raw.splitlines():
        if not line.startswith('CPU '):
            continue
        _, tid, clock, kind, *values = line.split()
        key = tid, int(clock.replace('.', '')), kind
        need(key not in events and len(values) == (2 if kind == 'wake' else 3), 'scheduler fields')
        events[key] = list(map(int, values))
    if events:
        expected = [(t, int(s+u), k) for t,s,u,k in re.findall(
            r'^I (\d+) (\d+)\.(\d{6}) (wake|run)$', raw, re.M)]
        need(set(events) <= set(expected) and len(set(expected)) == len(expected), 'scheduler mismatch')
        for key in set(expected) - set(events):
            need(key[2] == 'run', 'missing wake metadata')
            events[key] = None
    return events


def analyze(path, boot):
    raw = (path/'render.log').read_text()
    report, _ = check_run(path, '-wake-' in path.name, 0, boot, True)
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    _, hz = panel_intervals(raw, pid)
    rs_sender, = re.findall(r'^SUBMITTER (\d+) (\d+)$', raw, re.M)
    host, = re.findall(r'^TRACE (\d+)$', raw, re.M)
    need(raw.count('TRACECLOSED\n') == 1, 'trace cleanup')
    frames = calls(raw)
    cpu = scheduling(raw)
    data = timeline(raw, rs_sender[1])
    window, = re.findall(r'DevPace: window=(\d+),(\d+)', raw)
    lo, hi = map(int, window)
    # Local DPU clock is distinct from HAP monotonic. Trim both edges.
    def times(tag):
        return sorted({int(a+b) for a,b in re.findall('^'+tag+r' (\d+)\.(\d{6})', raw, re.M)})
    pulses, flushes = times('TE'), times('ATOMIC_FLUSH')
    starts = [t for t in times('DECON_FRAMESTART') if lo+30000 <= t <= hi-30000]
    need(len(starts) > 1 and starts[0]-lo < 90000 and hi-starts[-1] < 90000, 'window coverage')
    aligned = []
    for start in starts:
        flush = max(t for t in flushes if t <= start)
        hits = [i for i, f in enumerate(frames) if f['begin'] <= flush <= f['end']]
        need(len(hits) == 1, 'unmatched flush')
        i, = hits
        f = frames[i]
        need(sum(f['begin'] <= stamp <= f['end'] for stamp in flushes) == 1, 'flush mismatch')
        if not aligned or aligned[-1] != i:
            need(start <= f['end'], 'unmatched first scanout')
        else:
            need(start-starts[len(aligned)-1] <= 25000, 'unmatched repeated scanout')
        need(f['request'] and f['request']['sender'] == rs_sender[0] and
             f['request']['send'] in data[0], 'sender match')
        aligned.append(i)
    # One blocking ioctl can span two scanouts under a single flush.
    # Count both starts, but never infer a second Binder request.
    need(sorted(set(aligned)) == list(range(aligned[0], aligned[-1]+1)), 'skipped atomic')
    repeated = len(aligned)-len(set(aligned))
    gaps, slow = [], []
    for i, j, a, b in zip(aligned, aligned[1:], starts, starts[1:]):
        gaps.append(b-a)
        if b-a <= 25000:
            continue
        need(j == i+1, 'long gap within one ioctl')
        pulse = next(t for t in pulses if t > a+8000)
        need(pulse < b-8000 and pulse < a+25000, 'missed pulse not observed')
        item = classify(data, frames[i], frames[i+1], pulse)
        item.update(gap=b-a, pulse=pulse)
        if cpu and 'ready' in item:
            tid = rs_sender[1] if item['side'] == 'sender' else frames[j]['tid']
            item['wake_cpu'] = cpu[tid, pulse+item['ready'], 'wake']
            item['run_cpu'] = cpu[tid, pulse+item['scheduled'], 'run']
        slow.append(item)
    return dict(name=path.name, cpu_events=len(cpu), unknown_runs=sum(v is None for v in cpu.values()), ids=[host, *rs_sender], hz=hz, app=report, repeated=repeated, gaps=gaps, slow=slow)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    root = parser.parse_args().root
    before, after = [(root/f'{k}.log').read_text().splitlines()[:3] for k in ('before','after')]
    need(before == after and len(before) == 3, 'process change')
    runs = [analyze(root/f'{i}-{mode}-hlg', before[0]) for i, mode in
            enumerate(('steady','wake','wake','steady'), 1)]
    need(len({tuple(r['ids']) for r in runs}) == 1 and runs[0]['ids'][1] == before[1], 'identity change')
    slow = [item for r in runs for item in r['slow']]
    summary = dict(intervals=stats([v for r in runs for v in r['gaps']]),
                   sides=Counter(x['side'] for x in slow),
                   sender=Counter(x['phase'] for x in slow if x['side'] == 'sender'),
                   runnable=Counter(x['side'] for x in slow if 'ready' in x))
    (root/'submit.json').write_text(json.dumps(dict(runs=runs, summary=summary), indent=2)+'\n')
    print(summary)
