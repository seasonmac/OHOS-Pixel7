"""Compare numbered scanout frames with the post-seek OHAudio timeline."""
from pathlib import Path
import re
from statistics import median
import sys

from tools.video.check_clock import need
from tools.video.check_sink import p95


def check(text):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    need(text.count('\nfocused\n') == 2 and '\nDONE\n' in text and
         text.count('DEC Normal, H264') == 2, 'incomplete capture')
    history = '\n'.join(line for line in text.splitlines()
                        if re.match(r'^\S+\s+\S+\s+' + pid + r'\s+', line))
    before, after = history.split('LocalIJK seek=2000')
    need('LocalIJK state=2' in before and 'LocalIJK state=5' not in history
         and after.count('IjkPlayer onSeekComplete') == 1, 'seek callback')
    ticks = re.findall(r'LocalIJK tick=(\d+) end=(\d+) ms=(\d+)', before)
    need(ticks, 'missing request time')
    start, end, position = map(int, ticks[-1])
    need(11000 <= position < 13000 and 0 <= end-start <= 5, 'seek request')
    request = end * 1000
    scans = []
    for row in text.splitlines():
        if not row.startswith('scan '):
            continue
        t, n, gap, cost, te = map(int, row.split()[1:])
        need(1 <= n <= 720 and min(gap, cost, te) > 0, 'bad frame')
        if scans:
            need(t > scans[-1][0], 'time reversal')
            if scans[-1][1] == n:
                continue
        scans.append((t, n))
    split, = [i for i in range(1, len(scans)) if scans[i][1] < scans[i-1][1]]
    frames = scans[split:]
    first = frames[0][0]
    need(split > 120 and len(frames) > 210 and scans[split-1][1] > 300 and
         59 <= frames[0][1] <= 65 and 0 < first-request < 1000000, 'seek coverage')
    after = after.split("IjkPlayer onSeekComplete", 1)[1]
    mappings = [tuple(map(int, row)) for row in re.findall(
        r'IJKClock: map end=(-?\d+) us=(\d+) now=(\d+)', after)]
    need(len(mappings) >= 20, 'missing AAC anchors')
    need(all(a[1] < b[1] and a[2] < b[2] for a,b in zip(mappings, mappings[1:]))
         and mappings[0][2] < first+500000 and mappings[-1][2] >= frames[-1][0],
         'AAC coverage')
    origins = [pts-written for pts, written, now in mappings]
    origin = median(origins)
    need((1500000 < origin < 2200000 or -12000000 < origin < -8500000) and max(origins)-min(origins) <= 1000,
         'unstable media origin')
    samples = [tuple(map(int, row)) for row in re.findall(
        r'IJKClock: sink pos=(\d+) ns=(\d+) hz=(\d+) now=(\d+) written=(\d+) latency=(-?\d+)', after)]
    need(len(samples) >= 9, 'missing renderer clock')
    need(samples[0][3] < request+1500000 and samples[-1][3] >= frames[-1][0] and
         all(0 < b[1]-a[1] < 1500000000 and a[0] < b[0] for a,b in zip(samples, samples[1:])),
         'renderer coverage')
    anchors = []
    for pos, stamp, hz, now, written, latency in samples:
        need(hz == 48000 and pos > 0 and now > request and 0 < latency < 250000 and
             latency == written-(pos*1000000//hz+now-stamp//1000), 'renderer latency')
        anchors.append(stamp/1000-pos*1000000/hz)
    # Fit a 48 kHz timeline only for runs without a stall or clock discontinuity.
    zero = median(anchors)
    need(max(anchors)-min(anchors) < 10000, 'unstable output clock')
    need(abs(zero+2000000-origin-first) < 400000, 'wrong audio epoch')
    offsets = [(t-first, (t-zero+origin-(n-1)*1000000/30)/1000) for t,n in frames]
    gaps = [(b-a)/1000 for (a,_),(b,_) in zip(frames, frames[1:]) if a-first < 2000000]
    return dict(reset=origin>0, calibration_ms=round((samples[0][3]-request)/1000, 2), origin_ms=round(origin/1000, 2),
                transition_gap_ms=round((first-scans[split-1][0])/1000, 2),
                first_ms=round((first-request)/1000, 2),
                early_p95_ms=round(p95([abs(x) for t,x in offsets if t < 2000000]), 2),
                later_p95_ms=round(p95([abs(x) for t,x in offsets if t >= 2000000]), 2),
                early_max_gap_ms=round(max(gaps), 2))


if __name__ == '__main__':
    for name in sys.argv[1:]:
        print(name, check(Path(name).read_text()))
