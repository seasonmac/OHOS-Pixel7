"""Compare monotonic DMA fence intervals with independent DECON event trains."""
import argparse
from bisect import bisect_left
import json
from pathlib import Path
import re
from statistics import median

if __package__:
    from .check import need, stats
    from .queue_check import inspect
else:
    from check import need, stats
    from queue_check import inspect


def cycles(raw, lo, hi):
    # This device serializes one Exynos commit and one Mali wait. Fail closed
    # if concurrent waits or multiple controllers make that attribution unsafe.
    events = []
    ready = {}
    for line in raw.splitlines():
        if not line.startswith('DMA '):
            continue
        _, op, driver, context, seq, time = line.split()
        if driver == 'mali' and op == 'signaled':
            key = int(context), int(seq)
            need(key not in ready, 'duplicate Mali signal')
            ready[key] = int(time)
        if driver == 'exynos' or (driver == 'mali' and op.startswith('wait_')):
            events.append((driver, op, int(context), int(seq), int(time)))
    events.sort(key=lambda e: e[-1])
    idx = [i for i, e in enumerate(events) if e[:2] == ('exynos', 'signaled') and lo <= e[-1] <= hi]
    need(len(idx) >= 2 and events[idx[0]][-1]-lo < 60000 and hi-events[idx[-1]][-1] < 60000,
         'display fence coverage')
    result = []
    for i, j in zip(idx, idx[1:]):
        need(j-i == 4, 'interleaved or missing DMA events')
        prev, init, start, end, signal = events[i:j+1]
        need(init[:2] == ('exynos', 'init') and init[2:4] == signal[2:4] and
             prev[2] == signal[2] and prev[3]+1 == signal[3], 'display sequence')
        need(start[:2] == ('mali', 'wait_start') and end[:2] == ('mali', 'wait_end')
             and start[2:4] == end[2:4], 'Mali wait pair')
        need(start[2:4] in ready, 'missing Mali signal')
        done = ready[start[2:4]]
        result.append(dict(ready_before_prev=prev[-1]-done, ready_before_init=init[-1]-done,
                           signal=signal[-1], gap=signal[-1]-prev[-1], before=init[-1]-prev[-1],
                           setup=start[-1]-init[-1], wait=end[-1]-start[-1], after=signal[-1]-end[-1]))
    return result


def compare_clock(raw, rows):
    # Match by interval pattern over the entire window, never by nearest
    # timestamp. Require a unique, bounded fit and preserve the raw offset.
    starts = sorted({int(a+b) for a, b in re.findall(r'^DECON_FRAMESTART (\d+)\.(\d{6})$', raw, re.M)})
    fits = []
    for i, stamp in enumerate(starts):
        if abs(stamp-rows[0]['signal']) > 50000 or i+len(rows) > len(starts):
            continue
        offsets = [starts[i+j]-r['signal'] for j, r in enumerate(rows)]
        center = median(offsets)
        errors = sorted(abs(v-center) for v in offsets)
        if errors[int(len(rows)*0.95)] < 1000 and max(errors) < 4000:
            fits.append(dict(offset_us=center, worst_us=max(errors)))
    need(len(fits) == 1, 'ambiguous display clock fit')
    return fits[0]


def commit_clock(raw, rows):
    """Join only committed starts, retaining intervening scans without a flush."""
    def stamps(label):
        return sorted({int(a+b) for a, b in re.findall(
            rf'^{label} (\d+)\.(\d{{6}})$', raw, re.M)})

    starts, flushes, done = map(stamps, ('DECON_FRAMESTART', 'ATOMIC_FLUSH', 'DONE_US'))
    committed = []
    for i in range(1, len(starts)):
        left, right = (bisect_left(flushes, t) for t in starts[i-1:i+1])
        if left != right:
            committed.append((i, right-left))
    # Every signal must match. Never discard a signal or a flush to improve the fit.
    fits = []
    for k, (index, _) in enumerate(committed):
        if abs(starts[index] - rows[0]['signal']) > 50000:
            continue
        block = committed[k:k+len(rows)]
        if len(block) != len(rows) or any(n != 1 for _, n in block):
            continue
        offsets = [starts[j]-r['signal'] for (j, _), r in zip(block, rows)]
        center = median(offsets)
        errors = sorted(abs(v-center) for v in offsets)
        if errors[int(len(rows)*0.95)] >= 1000 or max(errors) >= 4000:
            continue
        matched = {j for j, _ in block}
        extra = [starts[j] for j in range(index, block[-1][0]+1) if j not in matched]
        for t in extra:
            j = bisect_left(starts, t)
            need(bisect_left(done, starts[j+1])-bisect_left(done, t) == 1,
                 'unconfirmed scan without flush')
        fits.append(dict(offset_us=center, worst_us=max(errors), extra_scans_us=extra))
    need(len(fits) == 1, 'ambiguous commit clock fit')
    return fits[0]


def summarize(rows):
    slow = [r for r in rows if r['gap'] > 25000]
    return dict(gaps=stats([r['gap'] for r in rows]), waits=stats([r['wait'] for r in rows]),
                ready_at_prev=sum(r['ready_before_prev'] >= 0 for r in slow),
                ready_at_init=sum(r['ready_before_init'] >= 0 for r in slow),
                late_init=sum(r['before'] > 16667 for r in slow),
                slow_parts={k: stats([r[k] for r in slow]) for k in ('before','setup','wait','after')}
                if slow else {})


def reuse_waits(frames):
    """Find the preceding use of the same slot, not the frame now being requested."""
    prior = {}
    result = []
    for frame in frames:
        if frame['acquire'] > 10000 and frame['release_in_request']:
            request = frame['request_time']
            release = request + frame['delay_to_release']
            previous = prior.get(frame['seq'])
            need(previous and previous['release_time'] == release, 'missing previous slot use')
            need(previous['flush_to_acquire'] is not None, 'missing consumer')
            taken = previous['flush_time'] + previous['flush_to_acquire']
            result.append(dict(frame=frame['frame'], previous=previous['frame'],
                               consumer=previous['consumer_tid'], releaser=previous['release_tid'],
                               consumed_before_request_us=request-taken,
                               request_to_release_us=release-request))
        prior[frame['seq']] = frame
    return result


def analyze(path, committed=False):
    report, _, _ = inspect(path)
    raw = (path/'render.log').read_text()
    window, = re.findall(r'DevPace: window=(\d+),(\d+)', raw)
    rows = cycles(raw, *map(int, window))
    result = dict(name=path.name, boot=report['boot'], rs=report['rs'], clock=(commit_clock if committed else compare_clock)(raw, rows),
                summary=summarize(rows), rows=rows)
    if committed:
        result['reuse'] = reuse_waits(report['frames'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--sdr', action='store_true', help='compare swipe SDR using atomic flush records')
    args = parser.parse_args()
    root = args.root
    if args.sdr:
        groups = {}
        identity = set()
        for fmt, indices in [('37', (1, 4)), ('64', (2, 3))]:
            runs = []
            for i in indices:
                path = root/f'{i}-swipe-{fmt}'
                run = analyze(path, committed=True)
                identity.add((run['boot'], run['rs']))
                runs.append(run)
            groups[fmt] = dict(runs=runs, summary=summarize([row for run in runs for row in run['rows']]))
        need(len(identity) == 1, 'boot or RS changed')
        (root/'sdr-fences.json').write_text(json.dumps(groups, indent=2)+'\n')
        for fmt, group in groups.items():
            print(fmt, group['summary'])
        raise SystemExit(0)
    runs = [analyze(root/f'{i}-{mode}-hlg') for i, mode in enumerate(('steady','wake','wake','steady'), 1)]
    need(len({(r['boot'], r['rs']) for r in runs}) == 1, 'boot or RS changed')
    combined = summarize([row for run in runs for row in run['rows']])
    (root/'fences.json').write_text(json.dumps(dict(runs=runs, combined=combined), indent=2)+'\n')
    print(combined)
