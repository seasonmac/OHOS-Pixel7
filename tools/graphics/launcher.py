"""Compare compositor submissions and DPU completions during fixed launcher swipes."""
import json
import math
from pathlib import Path
import re
import statistics
import sys


def require(ok, what):
    if not ok:
        raise ValueError(what)


def intervals(values, start):
    # Keep identical command-relative windows. Ignore idle periods between gestures.
    lo, hi = start + 550000, start + 1250000
    times = sorted({v for v in values if lo <= v <= hi})
    require(len(times) >= 2 and times[0]-lo < 60000 and hi-times[-1] < 60000,
            'missing window coverage')
    return [b-a for a, b in zip(times, times[1:])]


def summary(gaps, cycle):
    return dict(n=len(gaps), p95_ms=sorted(gaps)[math.ceil(.95*len(gaps))-1]/1000,
                max_ms=max(gaps)/1000, long=sum(x > 1.5*cycle for x in gaps),
                long_pct=round(100*sum(x > 1.5*cycle for x in gaps)/len(gaps), 2))


def pipeline(rounds, cycle):
    """Relate neighboring events by time only. Never infer buffer identity."""
    durations, waits, overlaps, gaps, starts, links = [], [], [], [], [], []
    unmatched = 0
    for nth, origin, data in rounds:
        groups = {}
        for t, name in sorted(set(data)):
            groups.setdefault(name, []).append(t)
        def window(key):
            return [t for t in groups.get(key, []) if 550000 <= t-origin <= 1250000]
        def between(key, a, b):
            return [t for t in groups.get(key, []) if a < t <= b]
        for key in ('DSIM_FRAMEDONE', 'ATOMIC_COMMIT', 'PREPARE_FB', 'ATOMIC_BEGIN',
                    'ATOMIC_FLUSH', 'DECON_FRAMESTART'):
            require(len(window(key)) >= 2, 'missing stage '+key)
        frames = window('DECON_FRAMESTART')
        starts.extend(intervals(frames, origin))
        links.extend(intervals(window('DSIM_FRAMEDONE'), origin))
        for a, b in zip(frames, frames[1:]):
            done = between('DECON_FRAMEDONE', a, b)
            commits = between('ATOMIC_COMMIT', a, b)
            if len(done) != 1 or len(commits) != 1:
                unmatched += 1
                continue
            durations.append(done[0]-a)
            waits.append(commits[0]-a)
            overlaps.append(commits[0] < done[0])
        finished = window('DECON_FRAMEDONE')
        for a, b in zip(finished, finished[1:]):
            if b-a <= 1.5*cycle:
                continue
            pulses = between('TE_INTERRUPT', a, b)
            # DSIM and DECON completion IRQs can be delivered in either
            # order. Include the end and exclude the previous completion
            # with a 1 ms tolerance. Record ambiguity if endpoints are absent.
            aligned = all(len(between('DSIM_FRAMEDONE', t-1000, t+1000)) == 1 for t in (a,b))
            record = dict(round=nth, offset_us=a-origin, gap_us=b-a,
                          starts=len(between('DECON_FRAMESTART', a, b)),
                          dsim=len(between('DSIM_FRAMEDONE', a+1000, b+1000)) if aligned else None)
            # Use the first TE inside the long gap as a common time reference.
            if pulses and record['starts'] == 1:
                stop = between('DECON_FRAMESTART', a, b)[0]
                for stage in ('PREPARE_FB', 'ATOMIC_COMMIT', 'ATOMIC_BEGIN', 'ATOMIC_FLUSH'):
                    stamps = between(stage, a, stop)
                    record[stage] = stamps[0]-pulses[0] if len(stamps) == 1 else None
            gaps.append(record)
    require(durations, 'no paired events')
    return dict(start=summary(starts, cycle), dsim=summary(links, cycle),
                matched=len(durations), unmatched=unmatched,
                start_done_median_us=statistics.median(durations),
                start_commit_median_us=statistics.median(waits),
                commit_before_done=sum(overlaps), gaps=gaps)


def parse(text, mode):
    text = text.replace('\nNICE_RESTORED\n', '\n')
    text = text.replace('\nAFFINITY_RESTORED\n', '\n')
    text = text.replace('\nTRACECLOSED\n', '\n')
    require('DONE\nRESTORED 90\nSuspendDevice is called' in text or
            re.search(r'DONE\nmode=90 rc=0\nRESTORED 90\nSuspendDevice is called', text),
            'incomplete or unrestored')
    require(f'activeMode: 1080x2400, refreshRate={mode}\n' in text, 'mode')
    chunks = text.split('ROUND ')[1:]
    require(len(chunks) == 6, 'round count')
    rss, levels, ids = [], set(), set()
    te, dpu, rs = [], [], []
    rounds = []
    for i, chunk in enumerate(chunks, 1):
        nth, pid, render = chunk.splitlines()[0].split()
        ids.add((pid, render))
        require(int(nth) == i and chunk.count('No Error\n') == 1, 'swipe')
        windows = re.findall(r'^EntryView +0 +'+pid+r' +(\d+) .*', chunk, re.M)
        require(len(windows) == 2 and windows == re.findall(r'^Focus window: (\d+) *$', chunk, re.M),
                'focus')
        stamps = re.findall(r'^(BEFORE|AFTER) (\S+) (\d+) (\d+) (\d+) (\d+) VmRSS:\s+(\d+) kB', chunk, re.M)
        require([s[0] for s in stamps] == ['BEFORE', 'AFTER'], 'stamps')
        for s in stamps:
            require(int(s[4]) == mode, 'panel')
            levels.add(int(s[5]))
            rss.append(int(s[6]))
        start = round(float(stamps[0][1])*1e6)
        # The debugfs ring overlaps across polls. Reject lost blocks using the
        # monotonically numbered TE events bracketing the measurement window.
        pulses = sorted({(int(a+b), int(c)) for a,b,c in re.findall(
            r'^< (\d+)\.(\d{6})> +TE_INTERRUPT\s+te cnt\((\d+)\)', chunk, re.M)
                         if start+530000 <= int(a+b) <= start+1270000})
        require(len(pulses) >= 2 and pulses[0][0] <= start+550000 and
                pulses[-1][0] >= start+1250000 and
                all(b[1] == a[1]+1 for a,b in zip(pulses, pulses[1:])), 'TE sequence')
        events = re.findall(r'^< (\d+)\.(\d{6})> +([A-Z_]+)', chunk, re.M)
        rounds.append((i, start, [(int(a+b), k) for a,b,k in events]))
        for dest, name in [(te, 'TE_INTERRUPT'), (dpu, 'DECON_FRAMEDONE')]:
            dest.extend(intervals((int(a+b) for a,b,k in events if k == name), start))
        rs.extend(intervals((int(s)//1000 for s in re.findall(r'^\d+$', chunk, re.M)), start))
    require(len(ids) == len(levels) == 1 and max(te) < 1.5*sum(te)/len(te), 'process, light or TE gap')
    cycle = sum(te)/len(te)
    extra = {}
    if 'PIPELINE_V1' in text or any(k not in ('TE_INTERRUPT', 'DECON_FRAMEDONE') for _,_,data in rounds for _,k in data):
        extra['pipeline'] = pipeline(rounds, cycle)
    return dict(**extra, boot=text.splitlines()[0], processes=ids.pop(), brightness=levels.pop(),
                mode=mode, te_hz=round(1e6/cycle, 2), rss_kib=[min(rss), max(rss)],
                dpu=summary(dpu, cycle), composer=summary(rs, cycle))


if __name__ == '__main__':
    if sys.argv[2:] == ['--mask']:
        if __package__:
            from .present.pacing import check_mask
        else:
            from present.pacing import check_mask
        rows = []
        for run, target in [('a90','ff'), ('n90','3f'), ('m90','3f'), ('c90','ff')]:
            text = (Path(sys.argv[1])/(run+'.log')).read_text()
            ipc = check_mask(text, target, 'ROUND 1 ', 'DONE\n')
            boot, = re.findall(r'^[0-9a-f-]{36}$', text, re.M)
            rows.append(dict(**parse(text[text.index(boot):], 90), mask=target, ipc=ipc))
        require(len({r['ipc'] for r in rows}) == 1, 'composer IPC changed')
    elif sys.argv[2:] == ['--priority']:
        rows = []
        senders = set()
        for run, target in [('a90',120), ('n90',110), ('m90',110), ('c90',120)]:
            text = (Path(sys.argv[1])/(run+'.log')).read_text()
            start, = re.findall(r'^PRIORITY (\d+) (\d+) (\d+)$', text, re.M)
            restored, = re.findall(r'^PRIORITY_RESTORED (\d+) (\d+) (\d+)$', text, re.M)
            require(start[2] == str(target) and restored == (*start[:2], '120') and
                    text.index('PRIORITY ') < text.index('ROUND 1 ') < text.index('DONE\n') <
                    text.index(f'PRIORITY_END {target}\n') < text.index('PRIORITY_RESTORED '), 'priority')
            boot, = re.findall(r'^[0-9a-f-]{36}$', text, re.M)
            row = parse(text[text.index(boot):], 90)
            require(row['processes'][1] == start[0], 'RS changed')
            senders.add(start[1])
            rows.append(dict(**row, priority=target, sender=start[1]))
        require(len(senders) == 1, 'sender changed')
    else:
        rows = [parse((Path(sys.argv[1])/(run+'.log')).read_text(), int(run[1:]))
                for run in ('a90','b60','c90')]
    require(len({(r['boot'],r['processes'],r['brightness']) for r in rows}) == 1, 'series mismatch')
    print(json.dumps(rows, indent=2))
