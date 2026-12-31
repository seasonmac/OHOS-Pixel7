"""Join scanout IDs with CLOCK_MONOTONIC present returns on panther."""
from pathlib import Path
import re
from statistics import median
import argparse

if __package__:
    from .check import need, times, stats
else:
    from check import need, times, stats


def parse(text, images, fmt=37):
    need('\nfocused\n' in text and '\nDONE\n' in text, 'incomplete scan')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    epoch, = re.findall(r'^\S+\s+\S+\s+' + pid + r'\s+.*DevPresent: epoch_us=(\d+)$', text, re.M)
    clean = '\n'.join(s for s in text.splitlines() if 'epoch_us=' not in s)
    period, first, _ = times(clean, fmt=fmt, images=images)
    returns = [int(epoch)+int(v) for line in clean.splitlines()
               if 'DevPresent: us[' in line and line.split()[2] == pid
               for v in line.split('=')[1].split()]
    rss, = re.findall(r'^VmRSS:\s+(\d+) kB', text, re.M)
    rows = [tuple(map(int, s.split()[1:])) for s in text.splitlines() if s.startswith('scan ')]
    return segments(rows, returns), int(rss), first, period


def segments(rows, returns):
    # Ignore launch animation; count the last 80 submissions of every block.
    valid = []
    for t, frame, gap, cost, done in rows:
        if frame == -1 and not valid:
            continue
        need(1 <= frame <= 480 and gap > 0 and cost > 0 and done > 0, 'invalid scan')
        if valid:
            a, b, c = valid[-1]
            need(t > a and frame > b and done >= c, 'nonmonotonic scan')
        valid.append((t, frame, done))
    need(valid and valid[0][1] <= 40 and valid[-1][1] == 480, 'truncated scan')
    groups = []
    for i in range(4):
        start = 120*i + 40
        window = [(t,n,c) for t,n,c in valid if start < n <= start+80]
        need(len(window) >= 2, 'missing block')
        delays = [t-returns[n-1] for t,n,c in window]
        need(min(delays) >= 0 and max(delays) < 500000, 'unmatched clocks')
        delta = window[-1][2]-window[0][2]
        need(abs(delta-(len(window)-1)) <= 5, 'counter mismatch')
        groups.append((delays, [b[0]-a[0] for a,b in zip(window,window[1:])], delta))
    return groups


def report(paths, images, fmt=37):
    runs = [parse((Path(p)/'run.log').read_text(), images, fmt) for p in paths]
    print('rss_kib', median(r[1] for r in runs), 'first_us', median(r[2] for r in runs),
          'vsync_ns', [r[3] for r in runs])
    for label, indices in [('direct',(0,3)), ('vsync',(1,2))]:
        blocks = [r[0][i] for r in runs for i in indices]
        ages = [x for b in blocks for x in b[0]]
        intervals = [x for b in blocks for x in b[1]]
        print(label, len(ages), '/', len(blocks)*80, 'counter_delta',sum(b[2] for b in blocks))
        print('observed', stats(intervals))
        print('age', stats(ages))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--format', type=int, choices=(4, 37, 43, 64), default=37)
    parser.add_argument('images', type=int, choices=(3, 4))
    parser.add_argument('paths', nargs='+')
    args = parser.parse_args()
    report(args.paths, args.images, args.format)
