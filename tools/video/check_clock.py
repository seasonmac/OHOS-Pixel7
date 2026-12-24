"""Compare OHBili IJK media position to observed 30 fps frame IDs."""
from bisect import bisect_left
from pathlib import Path
import re
from statistics import median
import math


def need(ok, label):
    if not ok:
        raise ValueError(label)


def check(text, fixed=True):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    need(text.count('\nfocused\n') == 2 and '\nDONE\n' in text, 'incomplete')
    logs = '\n'.join(s for s in text.splitlines() if re.match(r'^\S+\s+\S+\s+'+pid+r'\s+',s))
    states = re.findall(r'LocalIJK state=(\d+)',logs)
    need(states[:4] == ['0','1','2','4'] and all(x=='4' for x in states[4:]), 'missing completion')
    need('OMX.Exynos.AVC.Decoder SetSurface=0' in logs and 'OES swap=601 1920x1080 DMA-BUF' in logs,
         'decoder path')
    if fixed:
        need(re.findall(r'^pcm idle (\d+)$',text,re.M) == ['0'], 'PCM already active')
        active, = re.findall(r'^pcm active (\d+)$',text,re.M)
        need(int(active) >= 40 and 'OH_AudioRenderer_Start' in logs, 'missing audio output')
        cache = [(int(ms),int(packets)) for ms,packets in
                 re.findall(r'audio=(\d+) packets=(\d+) aac=true',logs)]
        need(len(cache)>=22 and cache[0][0]>15000 and cache[-1][0]<1000
             and cache[0][1]-cache[-1][1]>800, 'AAC queue not draining')
    interrupts = [sum(map(int,line.split()[1:9])) for line in text.splitlines() if line.endswith('MFC-0')]
    need(len(interrupts)==2 and interrupts[1]-interrupts[0]>420 and text.count('DEC Normal, H264')==2,
         'MFC not advancing')
    ticks = []
    for a,b,x in re.findall(r'LocalIJK tick=(\d+) end=(\d+) ms=(\d+)',logs):
        a,b,x = map(int,(a,b,x))
        need(0 <= b-a <= 10, 'slow clock query')
        ticks.append(((a+b)/2,x))
    need(len(ticks)>=22 and all(0 < b-a < 1500 and y > x for (a,x),(b,y) in zip(ticks,ticks[1:])),
         'invalid timeline')
    raw = [tuple(map(int,line.split()[1:])) for line in text.splitlines() if line.startswith('scan ')]
    times = [t for t,x in ticks]
    values = []
    gaps = []
    last = None
    for t,n,g,c,d in raw:
        t /= 1000
        need(1 <= n <= 720 and g>0 and c>0 and d>0, 'invalid optical code')
        if last:
            need(t>last[0] and n>=last[1] and d>=last[2], 'scan reversal')
            if n == last[1]:
                continue
            gaps.append(t-last[0])
        last = t,n,d
        i = bisect_left(times,t)
        need(0<i<len(times), 'outside clock')
        a,x = ticks[i-1]
        b,y = ticks[i]
        values.append(x+(y-x)*(t-a)/(b-a)-(n-1)*1000/30)
    need(len(values)>=440 and raw[0][1]<=200 and raw[-1][1]>=600, 'scan coverage')
    return values, gaps


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--video-only', action='store_true')
    parser.add_argument('logs', nargs='+', type=Path)
    args = parser.parse_args()
    for path in args.logs:
        values,gaps=check(path.read_text(), not args.video_only)
        print(path, dict(samples=len(values), median_ms=round(median(values),3),
              abs_p95_ms=round(sorted(map(abs,values))[math.ceil(.95*len(values))-1],3),
              interval_p95_ms=round(sorted(gaps)[math.ceil(.95*len(gaps))-1],3),
              max_gap_ms=round(max(gaps),3)))
