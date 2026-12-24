"""Match the 30 fps clock clip by decoder PTS, render order and observed ID."""
import argparse
from pathlib import Path
import re
from statistics import median

from tools.video.check_clock import need
from tools.video.check_gpu_sync import blocks
from tools.video.check_sink import measure, p95


def stages(text):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    streams = {'codec': [], 'swap': []}
    for line in text.splitlines():
        if 'FramePath: ' not in line or line.split()[2] != pid:
            continue
        stage, *batch = line.split('FramePath: ')[1].split()
        need(stage in streams and len(batch) == 10, 'incomplete batch')
        stream = streams[stage]
        for item in batch:
            idx, pts, ready, begin, end = map(int, item.split(','))
            need(idx == len(stream)+1 and 0 < ready <= begin <= end, 'broken record')
            need(not stream or begin >= stream[-1][-1], 'nonmonotonic submission')
            stream.append((pts, ready, begin, end))
    codec, swap = streams['codec'], streams['swap']
    need(min(len(codec), len(swap)) >= 690, 'incomplete trace')
    mapped = {}
    for (pts, ready, submit, done), (_, acquire, draw, swapped) in zip(codec, swap):
        n = round(pts*30/1000000)+1
        need(1 <= n <= 720 and abs((n-1)*1000000-pts*30) <= 30, 'wrong clip timeline')
        need(not mapped or n > next(reversed(mapped)), 'PTS order')
        need(submit <= acquire <= swapped, 'mismatched decoder and renderer')
        mapped[n] = (ready, submit, done, acquire, draw, swapped)
    return mapped


def joined(text):
    measure(text)
    blocks(text, 'finish')
    mapped = stages(text)
    rows = {}
    blind = {}
    for line in text.splitlines():
        if line.startswith('scan '):
            t, n, gap, cost, count = map(int, line.split()[1:])
            if n in rows:
                continue
            need(n in mapped and mapped[n][4] <= t, 'scan precedes draw or unmapped frame')
            rows[n] = (*mapped[n], t)
            blind[n] = gap
    # The maximum poll interval includes readback work, scheduling and ioctl time.
    # A large gap prevents precise attribution to the panel or compositor.
    long = [blind[n] for n in rows if n-1 in rows and rows[n][-1]-rows[n-1][-1] > 50000]
    print('long scans with poll gap >= one 60 Hz period', sum(g >= 16667 for g in long), '/', len(long))
    pairs = [(rows[n-1], rows[n]) for n in rows if n-1 in rows]
    need(len(pairs) >= 420, 'insufficient consecutive IDs')
    return pairs, len(rows)-1-len(pairs)


def panel_stats(text, mode):
    need(re.findall(r'^active=(\d+)$', text, re.M) == [mode, mode] and
         text.count('restored=90\n') == 1, 'unverified display mode')
    (a, start), (b, end) = re.findall(r'^te=(\d+) time=(\d+\.\d+)$', text, re.M)
    elapsed = float(end) - float(start)
    need(16 <= elapsed < 21 and int(b) > int(a), 'missing TE window')
    return (int(b)-int(a))/elapsed


def report(pairs):
    names = ['ready', 'submit', 'return', 'acquire', 'draw', 'swap', 'scan']
    intervals = [[(y-x)/1000 for x, y in zip(a,b)] for a,b in pairs]
    for stage, values in zip(names,zip(*intervals)):
        print(stage, 'median', round(median(values), 3), 'p95', round(p95(values), 3),
              'over50', sum(x > 50 for x in values))
    long = [v for v in intervals if v[-1] > 50]
    print('scan >45 and >55 ms', sum(v[-1] > 45 for v in intervals), sum(v[-1] > 55 for v in intervals))
    print('long scans', len(long), 'submit>50', sum(v[1] > 50 for v in long),
          'swap>50', sum(v[5] > 50 for v in long),
          'submit<=40 and swap<=40', sum(max(v[1],v[5]) <= 40 for v in long))
    for i, j in ((0,1), (1,3), (3,4), (4,5), (5,6)):
        values = [(b[j]-b[i])/1000 for _,b in pairs]
        print(names[i], 'to', names[j], 'median', round(median(values),3), 'p95', round(p95(values),3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['60', '90'])
    parser.add_argument('logs', type=Path, nargs='+')
    args = parser.parse_args()
    total = []
    boots = set()
    for path in args.logs:
        text = path.read_text()
        boot, = re.findall(r'^[0-9a-f-]{36}$', text, re.M)
        boots.add(boot)
        need(len(boots) == 1, 'different boots')
        if args.mode:
            print(path, 'TE Hz', round(panel_stats(text, args.mode), 3))
        pairs, skipped = joined(text)
        print(path, len(pairs), 'pairs, nonconsecutive', skipped)
        total.extend(pairs)
    report(total)
