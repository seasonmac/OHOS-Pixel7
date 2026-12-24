"""Join display interrupts to test IDs only across verified buffer transitions."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys

from tools.video.check_clock import need
from tools.video.check_frame_path import joined, panel_stats
from tools.video.check_sink import p95, renderer_clock


def calibrate(done, counts):
    # For a sampled cumulative count C, exactly C-base events in our window
    # happened by the time the kernel read that counter. Intersect all bounds.
    need(counts and all(b[0] >= a[0] and b[1] > a[2] for a,b in zip(counts, counts[1:])),
         'counter reset or timestamp overlap')
    need(0 <= counts[-1][0]-counts[0][0] <= len(done), 'missing display completions')
    candidates = []
    for base in range(counts[-1][0]-len(done), counts[0][0]+1):
        lo, hi = -100000, 100000
        for count, before, after in counts:
            i = count-base
            if i:
                lo = max(lo, done[i-1]-after)
            if i < len(done):
                hi = min(hi, done[i]-before)
        if lo <= hi:
            candidates.append((base, lo, hi))
    need(len(candidates) == 1, f'nonunique calibration {candidates}')
    base, lo, hi = candidates[0]
    need(hi-lo < 2000, 'clock uncertainty')
    return lo, hi


def match(text):
    events = defaultdict(list)
    scans, buffers = {}, {}
    for line in text.splitlines():
        if line.startswith('dpu '):
            _, stamp, kind, token = line.split()
            events[kind].append((int(stamp), int(token)))
        elif line.startswith('scan '):
            t, n, gap, cost, count = map(int, line.split()[1:])
            scans[t] = (n, count)
        elif line.startswith('buffer '):
            t, slot, before, after = map(int, line.split()[1:])
            need(slot > 0 and t <= before <= after, 'invalid slot or counter times')
            buffers[t] = (slot, before, after)
    need(scans.keys() == buffers.keys() and len(scans) > 450, 'buffer observations missing')
    for rows in events.values():
        need(all(b[0] > a[0] for a,b in zip(rows, rows[1:])), 'event sequence')
    done = [t for t,_ in events['DECON_FRAMEDONE']]
    starts = [t for t,_ in events['DECON_FRAMESTART']]
    te = [t for t,_ in events['TE_INTERRUPT']]
    prep = [t for t,_ in events['PREPARE_FB']]
    commit = [t for t,_ in events['ATOMIC_COMMIT']]
    need(len(done)>450 and len(te)>950 and len(prep)==len(commit), 'event coverage')
    need(all(14000 < b-a < 19000 for a,b in zip(te,te[1:])), 'missing or unexpected TE')
    need(all(0 <= c-p < 5000 for p,c in zip(prep,commit)), 'unexpected commit order')
    lo, hi = calibrate(done, [(count,*buffers[t][1:]) for t,(_,count) in scans.items()])
    # Learn the one-to-one permutation of the two independent token sets.
    observations = {}
    votes = defaultdict(Counter)
    for t, (n,_) in scans.items():
        i = bisect_right(commit, t+lo)-1
        if i < 0 or i != bisect_right(commit,t+hi)-1:
            continue
        slot = buffers[t][0]
        key = events['PREPARE_FB'][i][1]
        votes[slot][key] += 1
        observations[t] = (i,slot,key,n)
    mapping = {s: v.most_common(1)[0][0] for s,v in votes.items()}
    need(2 <= len(mapping) == len(set(mapping.values())) and 0 not in mapping.values(), 'ambiguous buffer pool')
    need(all(v[mapping[s]] >= 10 and v[mapping[s]] >= .95*sum(v.values()) for s,v in votes.items()),
         'unstable buffer identities')
    slots = {}
    for t,(i,slot,key,n) in observations.items():
        if mapping[slot] == key:
            need(i not in slots, 'duplicate commit')
            slots[i] = (n,t)
    need(len(slots) >= .95*len(scans), 'poor buffer coverage')
    ids = {}
    for i,(n,t) in slots.items():
        # If the preceding commit was missed, this might be a repeated ID.
        if i-1 not in slots or slots[i-1][0] >= n or i+1 >= len(commit):
            continue
        k = bisect_left(starts, commit[i])
        if k >= len(starts) or starts[k] >= commit[i+1]:
            continue
        start = starts[k]
        j = bisect_left(done,start)
        if j == len(done) or not 3000 < done[j]-start < 8000:
            continue
        pulse = min(range(max(0,bisect_left(te,start)-1),min(len(te),bisect_left(te,start)+1)),
                    key=lambda idx: abs(te[idx]-start))
        if abs(te[pulse]-start) > 1000:
            continue
        ids[n] = (t, start, done[j], pulse)
    pairs = [tuple(y-x for x,y in zip(ids[n-1],ids[n])) for n in ids if n-1 in ids]
    print('calibration_us', lo, hi, 'matches', len(slots), '/', len(scans), 'IDs',len(ids),'pairs',len(pairs))
    need(len(pairs) >= 350, 'insufficient matched transitions')
    return pairs, ids, (lo+hi)/2


def report(rows):
    for name, values in zip(('readback','start','done'), zip(*rows)):
        print(name, 'p95_us', p95(values), 'over50ms', sum(x > 50000 for x in values))
    print('cycles', Counter(p[3] for p in rows))
    print('readback>50ms by cycles',Counter(p[3] for p in rows if p[0]>50000))


if __name__ == '__main__':
    rows, delta, observed = [], [], []
    boots = set()
    for path in sys.argv[1:]:
        text = Path(path).read_text()
        print(path, 'TE', round(panel_stats(text, '90'), 3))
        joined(text)
        boots.add(text.splitlines()[0])
        need(len(boots) == 1, 'different boots')
        pairs, ids, shift = match(text)
        rows.extend(pairs)
        offset = renderer_clock(text)
        for n, (t, _, done, _) in ids.items():
            delta.append(offset(done-shift, n))
            observed.append((done-shift-t)/1000)
    report(rows)
    print('audio IDs', len(delta), 'completion minus scan median_ms', round(median(observed), 3),
          'audio minus video median_ms', round(median(delta), 3),
          'absolute p95_ms', round(p95(list(map(abs, delta))), 3))
