"""Compare the clock clip's renderer positions with matching scanout IDs."""
from bisect import bisect_left
import math
from pathlib import Path
import re
from statistics import median
import sys

from tools.video.check_clock import check, need


def renderer_clock(text):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    sink = []
    for line in text.splitlines():
        if 'IJKClock: sink ' not in line or line.split()[2] != pid:
            continue
        match = re.search(r'sink pos=(\d+) ns=(\d+) hz=(\d+) now=(\d+) written=(\d+) latency=(-?\d+)', line)
        need(match, 'invalid renderer log')
        pos, stamp, hz, now, written, latency = map(int, match.groups())
        need(hz == 48000 and pos > 0 and stamp > 0, 'unexpected renderer')
        need(latency == written - (pos*1000000//hz + now - stamp//1000), 'inconsistent clock')
        if sink:
            prev_stamp, prev_pos = sink[-1]
            need(0 < stamp-prev_stamp < 1500000000 and 0 < pos-prev_pos < 72000, 'renderer gap')
        sink.append((stamp, pos))
    need(len(sink) >= 21, 'missing renderer positions')
    times = [t for t, _ in sink]

    def offset(t, n):
        t *= 1000
        i = bisect_left(times, t)
        need(0 < i < len(sink), 'outside renderer timeline')
        a, x = sink[i-1]
        b, y = sink[i]
        return (x+(y-x)*(t-a)/(b-a))/48 - (n-1)*1000/30
    return offset


def measure(text):
    progress, gaps = check(text)
    offset = renderer_clock(text)
    offsets = []
    last = 0
    for line in text.splitlines():
        if not line.startswith('scan '):
            continue
        t, n, *_ = map(int, line.split()[1:])
        if last == n:
            continue
        last = n
        offsets.append(offset(t, n))
    need(len(progress) == len(offsets), 'unmatched scans')
    return offsets, progress, gaps


def p95(values):
    return sorted(values)[math.ceil(0.95*len(values))-1]


if __name__ == '__main__':
    all_offsets, all_gaps, relative, rss = [], [], [], []
    for name in sys.argv[1:]:
        text = Path(name).read_text()
        offsets, progress, gaps = measure(text)
        all_offsets.extend(offsets)
        all_gaps.extend(gaps)
        relative.extend(a-b for a, b in zip(progress, offsets))
        before, after = map(int, re.findall(r'^VmRSS:\s+(\d+) kB', text, re.M))
        rss.append(after)
        print(name, len(offsets), 'median_ms', round(median(offsets), 3),
              'abs_p95_ms', round(p95(list(map(abs, offsets))), 3),
              'ijk_minus_sink_ms', round(median([a-b for a, b in zip(progress, offsets)]), 3),
              'gap_p95_ms', round(p95(gaps), 3), 'over_50ms', sum(t > 50 for t in gaps))

    if all_offsets:
        print('combined', len(all_offsets), 'median_ms', round(median(all_offsets), 3),
              'abs_p95_ms', round(p95(list(map(abs, all_offsets))), 3),
              'ijk_minus_sink_ms', round(median(relative), 3),
              'gap_p95_ms', round(p95(all_gaps), 3), 'over_50ms', sum(t > 50 for t in all_gaps),
              'gaps', len(all_gaps), 'median_end_rss_kib', median(rss))
