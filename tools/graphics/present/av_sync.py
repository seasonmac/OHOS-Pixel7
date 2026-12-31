"""Estimate silent OHAudio vs 60 fps Vulkan scanout, positive = audio leads."""
from bisect import bisect_left
from pathlib import Path
from statistics import median
import re
import sys

if __package__:
    from .check import need, stats, times
else:
    from check import need, stats, times


def offsets(clocks, scans):
    need(len(clocks) >= 2 and all(t < u and x < y for (t,x),(u,y) in zip(clocks,clocks[1:])),
         'nonmonotonic audio clock')
    stamps = [t for t,_ in clocks]
    skew = []
    for t,frame in scans:
        i = bisect_left(stamps,t)
        need(0 < i < len(stamps), 'outside audio samples')
        left, a = clocks[i-1]
        right, b = clocks[i]
        position = a + (b-a)*(t-left)/(right-left)
        skew.append(round(position*1e6/48000 - (frame-1)*1e6/60))
    return skew


def parse(text, delay):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    need('\nfocused\n' in text and '\nDONE\n' in text and 'failed line=' not in text, 'incomplete')
    rows = [line.split('DevPresent: ')[1] for line in text.splitlines()
            if 'DevPresent: ' in line and line.split()[2] == pid]
    audio = [r for r in rows if r.startswith('audio')]
    need(len(audio) == 43 and audio[0] == f'audio_start={delay}' and audio[-1] == 'audio_released', 'audio lifecycle')
    clocks = []
    for frame, row in zip([*range(12,481,12),481], audio[1:-1]):
        match = re.fullmatch(r'audio=(\d+) pos=(\d+) ns=(\d+) written=(\d+) under=0',row)
        need(match, 'missing clock or underflow')
        n, pos, stamp, written = map(int,match.groups())
        need(n == frame and written >= pos > 0, 'inconsistent stream')
        clocks.append((stamp/1000,pos))
    clean = '\n'.join(line for line in text.splitlines()
                      if 'DevPresent: audio' not in line and 'DevPresent: epoch_us=' not in line)
    _, first, _ = times(clean)
    submitted = [int(v) for row in rows if row.startswith('us[') for v in row.split('=')[1].split()]
    intervals = [b-a for a,b in zip(submitted,submitted[1:])]
    scans = [tuple(map(int,s.split()[1:])) for s in text.splitlines() if s.startswith('scan ')]
    visible = [(t,n) for t,n,g,d,c in scans if n > 0]
    need(visible and visible[0][1] <= 60 and visible[-1][1] == 480 and
         all(a < b and t < u for (t,a),(u,b) in zip(visible,visible[1:])), 'bad scan sequence')
    window = [(t,n) for t,n in visible if 61 <= n <= 450]
    need(len(window) >= 360 and not any(n < 1 for t,n,g,d,c in scans if window[0][0] <= t <= window[-1][0]),
         'not enough scan coverage')
    return offsets(clocks,window), first, intervals


if __name__ == '__main__':
    pooled, gaps, starts, rss = [], [], [], []
    for path in sys.argv[2:]:
        text = Path(path).read_text()
        delay = int(sys.argv[1])
        values, first, intervals = parse(text, delay)
        starts.append(first)
        rss.append(int(re.search(r'VmRSS:\s+(\d+) kB', text)[1]))
        pooled.extend(values)
        gaps.extend(intervals)
        print(path, len(values), median(values), stats(list(map(abs,values)))['p95_us'],
              min(values), max(values), first, stats(intervals)['p95_us'],
              'start_gap_us', intervals[delay-1] if delay else None)
    print('first_us', median(starts), 'rss_kib', median(rss))
    print('present gaps', stats(gaps))
    print('pooled median_us',median(pooled),'absolute_p95_us',stats(list(map(abs,pooled)))['p95_us'])
