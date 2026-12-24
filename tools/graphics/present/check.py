"""Verify swapchain output and measure intervals between vkQueuePresentKHR returns."""
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys


def need(condition, label):
    if not condition:
        raise ValueError(label)


def times(text):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    rows = [line.split('DevPresent: ', 1)[1] for line in text.splitlines()
            if 'DevPresent: ' in line and line.split()[2] == pid]
    need(len(rows) == 43 and rows[0] == 'gpu=Mali-G710 target=1080x2292' and
         rows[1] == 'swap=1080x2292 format=37 images=4', 'unexpected render path')
    stamps = []
    for row in rows[2:-1]:
        label, *values = row.split()
        need(label == f'us[{len(stamps)}]=' and len(values) == 12, 'missing samples')
        stamps.extend(map(int, values))
    final = re.fullmatch(r'presented=480 period=(\d+)', rows[-1])
    need(final and int(final[1]) > 0 and stamps[0] > 0 and
         all(a < b for a, b in zip(stamps, stamps[1:])), 'invalid presentation timeline')
    groups = [[], []]
    for i, mode in enumerate((0, 1, 1, 0)):
        segment = stamps[120*i:120*(i+1)]
        groups[mode].extend(b-a for a, b in zip(segment, segment[1:]))
    return int(final[1]), stamps[0], groups


def frame(data):
    need(len(data) == 1080*2400*3, 'wrong capture resolution')
    for x, y, expected in [(270, 600, (255, 0, 0)), (810, 600, (0, 255, 0)),
                            (270, 1800, (0, 0, 255)), (810, 1800, (255, 255, 0)),
                            (540, 1200, (255, 255, 255))]:
        for row in range(y-8, y+8):
            for col in range(x-8, x+8):
                offset = 3*(row*1080+col)
                need(all(abs(data[offset+i]-v) <= 12 for i, v in enumerate(expected)),
                     f'bad color at {col},{row}')


def stats(values):
    p95 = sorted(values)[math.ceil(0.95*len(values))-1]
    return dict(n=len(values), median_us=median(values), p95_us=p95, max_us=max(values),
                short_5ms=sum(v < 5000 for v in values), long_25ms=sum(v > 25000 for v in values),
                long_50ms=sum(v > 50000 for v in values))


def main(paths):
    combined = [[], []]
    for path in paths:
        log = (path/'render.log').read_text()
        period, first, groups = times(log)
        rss, = re.findall(r'^VmRSS:\s+(\d+) kB$', log, re.M)
        frame(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path/'frame.jpeg',
                                       '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']))
        print(path.name, 'period_ns', period, 'first_return_us', first, 'rss_kib', rss)
        for pool, block in zip(combined, groups):
            pool.extend(block)
    for title, values in zip(['FIFO', 'FIFO+VSync'], combined):
        print(title, stats(values))


if __name__ == '__main__':
    main(map(Path, sys.argv[1:]))
