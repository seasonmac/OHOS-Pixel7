"""Correlate Vulkan calls and RenderService spans using CLOCK_MONOTONIC."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re

if __package__:
    from .check import need, stats
    from .pacing import check_run, panel_intervals
else:
    from check import need, stats
    from pacing import check_run, panel_intervals


@dataclass(frozen=True)
class Span:
    op: str
    seq: int
    begin: int
    end: int
    tid: int


def parse_spans(text):
    count, = re.findall(r'^QCOUNT (\d+) (\d+) (\d+) (\d+)$', text, re.M)
    stored, written, closed, pending = map(int, count)
    rs, = re.findall(r'^QCLOSED (\d+)$', text, re.M)
    need(stored == written and written > 0, 'trace overwritten')
    by_queue = defaultdict(list)
    for line in text.splitlines():
        if line.startswith('Q '):
            _, op, key, seq, start, end, tid = line.split()
            item = Span(op, int(seq), int(start), int(end), int(tid))
            need(item.op in ('R', 'F', 'A', 'L', 'D') and item.end >= item.begin > 0, 'bad span')
            by_queue[int(key)].append(item)
    need(sum(map(len, by_queue.values())) == closed and closed > 0, 'incomplete queue log')
    return by_queue, int(rs), pending


def frame_windows(text, pid):
    prefix = r'^\S+\s+\S+\s+' + re.escape(pid) + r'\s+\d+ I A01200/'
    window, = re.findall(prefix + r'DevPace: window=(\d+),(\d+)$', text, re.M)
    lo, hi = map(int, window)
    stamps = [int(v) for row in re.findall(prefix + r'DevPresent: us\[\d+\]= (.*)$', text, re.M)
              for v in row.split()]
    stages = [list(map(int, v.split(','))) for row in re.findall(
        prefix + r'DevPace: early=0 start=\d+ (.*)$', text, re.M) for v in row.split()]
    need(len(stamps) == 480 and len(stages) == 240, 'expected ordinary pacing')
    origin = lo - stamps[120]
    need(origin + stamps[359] == hi, 'clock mismatch')
    windows = []
    for i, row in enumerate(stages, 120):
        fence, wait, acquire, submit, present = row
        need(sum(row) == stamps[i]-stamps[i-1], 'timing mismatch')
        end = origin + stamps[i]
        windows.append((end-present-submit-acquire, end-present-submit, end-present, end))
    return windows


def align(queues, windows, images):
    # Do not infer ownership from a window name, PID or the busiest queue.
    # Require one complete R and one F inside each corresponding Vulkan call.
    matches = []
    for key, spans in queues.items():
        requests = [x for x in spans if x.op == 'R']
        flushes = [x for x in spans if x.op == 'F']
        pairs = []
        for start, acquired, present, end in windows:
            req = [x for x in requests if start <= x.begin and x.end <= acquired]
            flush = [x for x in flushes if present <= x.begin and x.end <= end]
            if len(req) != 1 or len(flush) != 1:
                break
            pairs.append((req[0], flush[0]))
        if len(pairs) == len(windows):
            matches.append((key, pairs))
    need(len(matches) == 1, 'no unique fully aligned queue')
    key, pairs = matches[0]
    need(len({flush.seq for _, flush in pairs}) == images, 'unexpected active slots')
    return key, pairs


def correlate(spans, pairs, windows):
    release = [x for x in spans if x.op == 'L']
    consumer = [x for x in spans if x.op == 'A' and x.seq]
    dropped = [x for x in spans if x.op == 'D']
    rows = []
    for i, (req, flush) in enumerate(pairs):
        start, acquired, present, end = windows[i]
        later = [x for x in release if x.seq == flush.seq and x.begin >= flush.begin]
        need(later, 'no subsequent release')
        freed = min(later, key=lambda x: x.begin)
        need(not any(x.op == 'F' and x.seq == flush.seq and flush.begin < x.begin < freed.begin
                     for x in spans), 'reused before release')
        overlap = [x for x in release if x.seq == flush.seq and req.begin <= x.begin <= req.end]
        need(len(overlap) <= 1, 'multiple releases of one slot')
        taken = [x for x in consumer if x.seq == flush.seq and flush.begin <= x.begin < freed.begin]
        drop = [x for x in dropped if x.seq == flush.seq and flush.begin <= x.begin < freed.begin]
        need(len(taken)+len(drop) <= 1, 'ambiguous consumer')
        rows.append(dict(frame=i+121, seq=flush.seq, acquire=acquired-start, request=req.end-req.begin,
                         release_in_request=bool(overlap),
                         delay_to_release=overlap[0].begin-req.begin if overlap else None,
                         release_entry_to_return=req.end-overlap[0].begin if overlap else None,
                         hold=freed.begin-flush.begin, flush_to_acquire=taken[0].begin-flush.begin if taken else None,
                         consumer_tid=taken[0].tid if taken else None, drop=bool(drop),
                         release_tid=freed.tid, flush_time=flush.begin, release_time=freed.begin,
                         request_time=req.begin, present=end-present))
    return rows


def phase(rows, raw):
    # Temporal proximity only. DECON events have no Vulkan frame identity.
    done = sorted({int(a+b) for a, b in re.findall(r'^DONE_US (\d+)\.(\d{6})$', raw, re.M)})
    for row in rows:
        t = row['release_time']
        i = bisect_right(done, t)
        row['since_done'] = t - done[i-1] if 0 < i < len(done) else None


def aggregate(rows):
    slow = [r for r in rows if r['acquire'] > 10000]
    blocked = [r for r in slow if r['release_in_request']]
    sampled = [r['flush_to_acquire'] for r in rows if r['flush_to_acquire'] is not None]
    held = [r['hold'] - r['flush_to_acquire'] for r in rows if r['flush_to_acquire'] is not None]
    previous = [r['since_done'] for r in rows if r.get('since_done') is not None]
    return dict(queue_frames=len(rows), slow=len(slow), reused_during_slow=len(blocked),
                slow_request_us=stats([r['request'] for r in slow]) if slow else None,
                until_release_us=stats([r['delay_to_release'] for r in blocked]) if blocked else None,
                release_entry_to_return_us=stats([r['release_entry_to_return'] for r in blocked]) if blocked else None,
                hold_us=stats([r['hold'] for r in rows]), dropped=sum(r['drop'] for r in rows),
                release_threads=dict(Counter(r['release_tid'] for r in rows)),
                since_done_us=stats(previous) if previous else None,
                acquire_to_release_us=stats(held) if held else None,
                consume_us=stats(sampled) if sampled else None)


def inspect(path):
    _, mode, fmt = path.name.split('-')
    need(mode in ('wake', 'steady') and fmt in ('hlg', 'hlg3', 'hlg5'), 'trial')
    images = {'hlg3': 3, 'hlg': 4, 'hlg5': 5}[fmt]
    raw = (path/'render.log').read_text()
    boot, = re.findall(r'^[0-9a-f-]{36}$', raw, re.M)
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    report, stages = check_run(path, mode == 'wake', 0, boot, True, images)
    panel, hz = panel_intervals(raw, pid)
    queues, rs, pending = parse_spans(raw)
    windows = frame_windows(raw, pid)
    key, pairs = align(queues, windows, images)
    rows = correlate(queues[key], pairs, windows)
    phase(rows, raw)
    report.update(aggregate(rows), rs=rs, boot=boot, queue=key, pending=pending,
                  dpu=stats(panel), te_hz=hz, frames=rows)
    return report, panel, [sum(row) for row in stages]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--matrix', action='store_true', help='require two runs per mode and image count')
    args = parser.parse_args()
    results = []
    grouped = defaultdict(lambda: ([], [], []))
    for path in sorted(args.root.glob('[0-9]*-*'), key=lambda p: int(p.name.split('-')[0])):
        if not path.is_dir():
            continue
        report, panel, times = inspect(path)
        results.append(report)
        rows, dpu, submits = grouped[path.name.split('-',1)[1]]
        rows.extend(report['frames'])
        dpu.extend(panel)
        submits.extend(times)
    need(len({(r['boot'], r['rs']) for r in results}) == 1, 'boot or RS changed')
    if args.matrix:
        expected = {f'{mode}-{fmt}' for mode in ('steady', 'wake') for fmt in ('hlg3', 'hlg', 'hlg5')}
        need(set(grouped) == expected and all(len(v[0]) == 480 for v in grouped.values()),
             'incomplete depth comparison')
        need(all(r['consume_us'] and r['consume_us']['n'] + r['dropped'] == 240 for r in results),
             'unclassified consumer')
    summary = {k: dict(**aggregate(rows), dpu=stats(dpu), submits=stats(times))
               for k, (rows, dpu, times) in grouped.items()}
    (args.root/'queues.json').write_text(json.dumps(dict(results=results, groups=summary), indent=2)+'\n')
    for k, v in summary.items():
        print(k, 'slow', v['slow'], 'reuse', v['reused_during_slow'], 'hold', v['hold_us']['median_us'],
              'dpu_p95', v['dpu']['p95_us'])
