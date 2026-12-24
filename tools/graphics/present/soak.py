"""Validate one uninterrupted, five-minute DevProbe Vulkan session."""
from pathlib import Path
import re
from statistics import median
import sys


def need(ok, label):
    if not ok:
        raise ValueError(label)


def metrics(text, complete=True):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    need('\nfocused\n' in text and 'failed line=' not in text, 'focus or renderer error')
    # Periodic hilog reads overlap, and a final full dump may have rotated.
    messages = [s.split('DevPresent: ', 1)[1] for s in text.splitlines()
                if 'DevPresent: ' in s and s.split()[2] == pid]
    need('gpu=Mali-G710 target=1080x2292' in messages and
         'swap=1080x2292 format=37 images=4' in messages, 'wrong render path')
    first, = {int(s.split('=')[1]) for s in messages if s.startswith('first_us=')}
    batches = {}
    for row in messages:
        if not row.startswith('batch='):
            continue
        match = re.fullmatch(r'batch=(\d+) us=(\d+) p95=(\d+) max=(\d+) slow=(\d+) stalls=(\d+)', row)
        need(match, 'batch format')
        frame, elapsed, p95, worst, slow, stalls = map(int, match.groups())
        need(0 < p95 <= worst and stalls <= slow <= (299 if frame == 300 else 300)
             and (stalls > 0) == (worst > 50000) and (slow > 0) == (worst > 25000), 'batch statistics')
        values = (elapsed, p95, worst, slow, stalls)
        need(batches.setdefault(frame, values) == values, 'conflicting batch')
    need(batches and sorted(batches) == list(range(300, len(batches)*300+1, 300)), 'batch gap')
    ordered = [batches[i] for i in sorted(batches)]
    need(first > 0 and first < ordered[0][0] and
         all(a[0] < b[0] for a,b in zip(ordered,ordered[1:])), 'clock reversal')
    parts = text.split('\nsample ')[1:]
    rss, gpu, temps, counts, stamps, scans = [], [], [], [], [], 0
    scan_times = []
    for index, part in enumerate(parts, 1):
        if not complete and index == len(parts):
            break
        fields = part.splitlines()[0].split()
        need(int(fields[0]) == index, 'sample gap')
        stamps.append(float(fields[1]))
        temps.append(int(fields[2]))
        gpu.append(int(fields[3]))
        rss.append(int(re.search(r'VmRSS:\s+(\d+) kB', part)[1]))
        window = [tuple(map(int, line.split()[1:])) for line in part.splitlines() if line.startswith('scan ')]
        need(window and all(1 <= n <= 480 and g > 0 and cost > 0 and c > 0
                            for t,n,g,cost,c in window), 'invalid marker or color')
        for t,n,g,cost,c in window:
            if counts:
                need(c >= counts[-1] and t > scan_times[-1], 'controller counter or clock reset')
            counts.append(c)
            scan_times.append(t)
        scans += len(window)
        if index < len(parts):
            need(len(window) >= 4 and window[-1][4]-window[0][4] >= 2 and
                 all(a[0] < b[0] and 0 < (b[1]-a[1]) % 480 < 20
                     for a,b in zip(window,window[1:])), 'scanout stalled')
    need(stamps and all(0 < b-a < 10 for a,b in zip(stamps,stamps[1:])), 'sampling gap')
    need(all(0 < t < 400 for t in temps) and min(rss) > 0 and min(gpu) > 0, 'missing load counters')
    if complete:
        need(window[-1][1] == 240, 'final frame not observed')
        period, = {int(m.split('period=')[1]) for m in messages if m.startswith('presented=18000 period=')}
        need(period > 0 and len(batches) == 60 and '\nDONE\n' in text and 'SuspendDevice is called' in text,
             'incomplete session')
        need(stamps[-1]-stamps[0] > 0 and
             0.9 < (counts[-1]-counts[0]) / 18000 < 1.1, 'controller count mismatch')
        need(len(stamps) >= 50 and abs(stamps[-1]-stamps[0]-ordered[-1][0]/1e6) < 10, 'incomplete monitoring')
    return dict(controller_hz=round(1e6*(counts[-1]-counts[0])/(scan_times[-1]-scan_times[0]),2)
                if len(scan_times)>1 else None, frames=len(batches)*300, first_us=first, elapsed_us=ordered[-1][0],
                p95_us_by_batch=[median(r[1] for r in ordered[i:i+12]) for i in range(0,len(ordered),12)],
                worst_us=max(r[2] for r in ordered), slow=sum(r[3] for r in ordered),
                stalls=sum(r[4] for r in ordered), samples=len(stamps), scans=scans,
                done_delta=counts[-1]-counts[0], rss_kib=(rss[0],max(rss),rss[-1]),
                gpu_bytes=(gpu[0],max(gpu),gpu[-1]), temp_decic=(temps[0],max(temps),temps[-1]))


if __name__ == '__main__':
    print(metrics(Path(sys.argv[1]).read_text(), '--partial' not in sys.argv))
