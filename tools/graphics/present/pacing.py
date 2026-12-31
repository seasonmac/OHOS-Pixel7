"""Reconcile HAP phase timings and, when requested, count independent DPU completions."""
import argparse
import json
from pathlib import Path
import re
from statistics import median

if __package__:
    from .check import need, resume, stats, times
    from .hdr_check import inspect
else:
    from check import need, resume, stats, times
    from hdr_check import inspect

STAGES = ('previous_fence_and_loop', 'vsync_wait', 'acquire', 'record_submit', 'present')
ORDER = ['steady-hlg', 'wake-hlgNext', 'steady-hlgNext', 'wake-hlg',
         'wake-hlg', 'steady-hlgNext', 'wake-hlgNext', 'steady-hlg']


def stages(lines, early, deltas):
    need(len(lines) == 24, 'missing timing blocks')
    samples = []
    for i, line in enumerate(lines):
        mode, start, *entries = line.split()
        need(mode == f'early={int(early)}' and start == f'start={120+10*i}' and len(entries) == 10,
             'timing block order or variant')
        for entry in entries:
            row = tuple(map(int, entry.split(',')))
            need(len(row) == 5 and min(row) >= 0 and sum(row) > 0, 'invalid timing row')
            samples.append(row)
    # check.times excludes each 120-frame segment's first interval.
    paired = samples[1:120] + samples[121:]
    need([sum(row) for row in paired] == deltas, 'stages disagree with present timestamps')
    return paired


def summarize(samples):
    intervals = [sum(row) for row in samples]
    result = stats(intervals)
    slow = [row for row in samples if sum(row) > 25000]
    result['slow_pct'] = round(100 * len(slow) / len(samples), 2)
    result['stages'] = {}
    for i, name in enumerate(STAGES):
        total = stats([row[i] for row in samples])
        result['stages'][name] = dict(p95_us=total['p95_us'], median_us=total['median_us'],
                                      slow_median_us=median(row[i] for row in slow) if slow else None,
                                      slow_gt_10ms=sum(row[i] > 10000 for row in slow))
    return result


def panel_intervals(raw, pid):
    window, = re.findall(r'^\S+\s+\S+\s+' + pid + r'\s+\d+ I A01200/DevPace: window=(\d+),(\d+)$', raw, re.M)
    lo, hi = map(int, window)
    # The 240 paced submissions span entries 120..359 in the app's timestamp array.
    stamps = re.findall(r' I A01200/DevPresent: us\[(120|348)\]= ([0-9 ]+)$', raw, re.M)
    need([i for i, _ in stamps] == ['120', '348'], 'missing window endpoints')
    need(hi-lo == int(stamps[1][1].split()[-1]) - int(stamps[0][1].split()[0]), 'window mismatch')
    te = sorted({(int(a+b), int(c)) for a,b,c in re.findall(r'^TE (\d+)\.(\d{6}) (\d+)$', raw, re.M)
                 if lo <= int(a+b) <= hi})
    need(len(te) >= 2 and te[0][0]-lo < 20000 and hi-te[-1][0] < 20000 and
         all(b[1] == a[1]+1 and 0 < b[0]-a[0] < 25000 for a,b in zip(te,te[1:])), 'TE coverage')
    done = sorted({int(a+b) for a,b in re.findall(r'^DONE_US (\d+)\.(\d{6})$', raw, re.M)
                   if lo <= int(a+b) <= hi})
    need(len(done) >= 2 and done[0]-lo < 60000 and hi-done[-1] < 60000, 'DPU coverage')
    return [b-a for a,b in zip(done,done[1:])], round(1e6*(len(te)-1)/(te[-1][0]-te[0][0]), 2)


def check_run(path, wake, early, boot, sampled, images=4):
    _, valid = inspect(path, 'hlg', wake, images)
    need(valid, 'metadata lost')
    return measured_run(path, wake, early, boot, sampled, images, 64)


def measured_run(path, wake, early, boot, sampled, images, fmt):
    raw = (path/'render.log').read_text()
    need(raw.splitlines().count(boot) == 1, 'boot changed')
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    timeline, restored = resume(raw, fmt, images) if wake else (raw, None)
    period, first, groups = times(timeline, fmt, images)
    logs = re.findall(r'^\S+\s+\S+\s+' + pid + r'\s+\d+ I A01200/DevPace: (early=.+)$', raw, re.M)
    rows = stages(logs, early, groups[1])
    rss, = re.findall(r'^VmRSS:\s+(\d+) kB$', raw, re.M)
    report = dict(name=path.name, period_ns=period, first_us=first, restored_ms=restored,
                  rss_kib=int(rss), **summarize(rows))
    observations = re.findall(r'^SAMPLE (\S+) (\d+) (\d+) (\d+) (\d+)$', raw, re.M)
    need(len(observations) == (36 if sampled else 0), 'sample count')
    if sampled:
        ticks = [float(s[0]) for s in observations]
        need(all(a < b for a,b in zip(ticks, ticks[1:])), 'unordered telemetry')
        for i, key in enumerate(('gpu_khz', 'util', 'mif_khz', 'temp_mc'), 1):
            vals = [int(row[i]) for row in observations]
            report[key] = [min(vals), median(vals), max(vals)]
    return report, rows


def verify_floor(raw, report, trial):
    expected = 400000 if trial else 202000
    need(re.findall(r'^FLOOR (\d+)$', raw, re.M) == [str(expected)], 'wrong floor')
    need(re.findall(r'^RESTORED (\d+)$', raw, re.M) == (['202000'] if trial else []),
         'missing frequency restoration')
    # No claim of a clock comparison when the kernel did not apply the hint.
    need(report['gpu_khz'][1] == expected, 'GPU median differs from floor')


def check_priority(raw, rs, target):
    start, = re.findall(r'^PRIORITY (\d+) (\d+) (\d+)$', raw, re.M)
    restored, = re.findall(r'^PRIORITY_RESTORED (\d+) (\d+) (\d+)$', raw, re.M)
    end, = re.findall(r'^PRIORITY_END (\d+)$', raw, re.M)
    need(start[0] == rs and start[2] == end == str(target) and
         restored == (rs, start[1], '120'), 'sender priority or restore mismatch')
    need(raw.index('PRIORITY ') < raw.index('SAMPLE ') < raw.rindex('SAMPLE ') <
         raw.index('PRIORITY_END ') < raw.index('PRIORITY_RESTORED '), 'priority window')
    return start[1]


def check_mask(raw, target, start='SAMPLE ', finish='SAMPLE '):
    def marker(name):
        match, = re.findall(r'^'+name+r' (\d+) (ff|3f) ((?:\d+ )*\d+)$', raw, re.M)
        host, mask, tasks = match
        tids = tuple(tasks.split())
        need(len(tids) == len(set(tids)), 'repeated IPC thread')
        return host, mask, tids

    host, mask, tids = marker('MASK')
    need(mask == target and marker('MASK_END') == (host, mask, tids) and
         marker('MASK_RESTORED') == (host, 'ff', tids), 'mask or IPC identity')
    need(raw.index('MASK ') < raw.index(start) < raw.rindex(finish) <
         raw.index('MASK_END ') < raw.index('MASK_RESTORED '), 'mask window')
    return (host, *tids)


def compare(root, sampled, gpu=False, acquire=False, panel=False, depth=False, priority=False, reverse=False, mask=False):
    before = (root/'before.log').read_text().splitlines()[:3]
    after = (root/'after.log').read_text().splitlines()[:3]
    need(before == after and len(before) == 3 and all(i.isdigit() for i in before[1:]),
         'boot or processes changed')
    combined, runs, hardware = {}, [], {}
    for i, label in enumerate(ORDER, 1):
        if gpu:
            label = label.replace('Next', '400')
        if acquire:
            label = label.replace('Next', 'Acquire')
        if depth:
            label = label.replace('Next', '3')
        if priority or mask:
            suffix = 'Mask' if mask else 'Nice'
            if reverse:
                label = label.removesuffix('Next') if label.endswith('Next') else label+suffix
            else:
                label = label.replace('Next', suffix)
        path = root/f'{i}-{label}'
        report, rows = check_run(path, label.startswith('wake'),
                                 2 if label.endswith('Acquire') else int(label.endswith('Next')), before[0], sampled,
                                 3 if label.endswith('hlg3') else 4)
        if gpu:
            verify_floor((path/'render.log').read_text(), report, label.endswith('400'))
        if priority:
            report['sender'] = check_priority((path/'render.log').read_text(), before[1],
                                              110 if label.endswith('Nice') else 120)
        if mask:
            report['ipc'] = check_mask((path/'render.log').read_text(), '3f' if label.endswith('Mask') else 'ff')
        if panel:
            raw = (path/'render.log').read_text()
            pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
            gaps, report['te_hz'] = panel_intervals(raw, pid)
            report['dpu'] = stats(gaps)
            hardware.setdefault(label, []).extend(gaps)
        combined.setdefault(label, []).extend(rows)
        runs.append(report)
    if priority:
        need(len({r['sender'] for r in runs}) == 1, 'sender changed')
    if mask:
        need(len({r['ipc'] for r in runs}) == 1, 'IPC threads changed')
    return dict(boot=before[0], sampled=sampled, runs=runs,
                hardware={label: stats(gaps) for label, gaps in hardware.items()},
                groups={label: summarize(rows) for label, rows in combined.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--no-samples', action='store_true')
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument('--mask', action='store_true')
    trial.add_argument('--mask-reverse', action='store_true')
    trial.add_argument('--priority-reverse', action='store_true')
    trial.add_argument('--priority', action='store_true')
    trial.add_argument('--depth', action='store_true')
    trial.add_argument('--gpu', action='store_true')
    trial.add_argument('--acquire', action='store_true')
    parser.add_argument('--panel', action='store_true')
    args = parser.parse_args()
    if args.priority_reverse:
        args.priority = True
    if args.mask_reverse:
        args.mask = True
    if (args.gpu or args.panel or args.priority or args.mask) and args.no_samples:
        parser.error('GPU and panel comparisons require telemetry')
    summary = compare(args.root, not args.no_samples, args.gpu, args.acquire, args.panel, args.depth,
                      args.priority, args.priority_reverse or args.mask_reverse, args.mask)
    (args.root/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    for name, result in summary['groups'].items():
        print(name, 'p95_us', result['p95_us'], 'over_25ms_pct', result['slow_pct'],
              'under_5ms', result['short_5ms'])
