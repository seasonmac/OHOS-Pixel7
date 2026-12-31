"""Verify swapchain output and measure intervals between vkQueuePresentKHR returns."""
from datetime import datetime
import math
from pathlib import Path
import re
from statistics import median
import subprocess


def need(condition, label):
    if not condition:
        raise ValueError(label)


def wake_states(text, swipe=False):
    states = re.findall(r'^Current State: (\w+)\b', text, re.M)
    need(states == ['AWAKE', 'SLEEP', 'AWAKE'], 'incomplete wake sequence')

    if swipe:
        (lock, original, restored), = re.findall(r'^swipe_from=(\d+) original_window=(\d+)\nNo Error\nswipe_to=(\d+)$', text, re.M)
        need(lock != original == restored, 'swipe did not return to original window')
        need(text.rindex('Current State: AWAKE') < text.index('swipe_from=') and
             text.count('start ability successfully.') == 1 and
             'start ability' not in text.split('original=', 1)[-1] and 'Error Code:' not in text,
             'unexpected launch during swipe')


def resume(text, fmt=37, images=4):
    original, = re.findall(r'^original=(\d+)$', text, re.M)
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    need(pid == original, 'process changed')
    events = []
    tail = []
    released = False
    for line in text.splitlines():
        if '/DevLife: ' not in line and '/DevPresent: ' not in line:
            continue
        parts = line.split()
        if parts[2] != pid:
            continue
        msg = line.split(': ', 1)[1]
        msg = re.sub(r'^\[.*?\] ', '', msg)
        if released:
            tail.append(line)
        if msg == 'released':
            released = True
        if msg.startswith('us['):
            continue
        stamp = datetime.strptime(parts[1], '%H:%M:%S.%f')
        events.append((msg, stamp))
    gpu = 'gpu=Mali-G710 target=1080x2292'
    swap = f'swap=1080x2292 format={fmt} images={images}'
    start = ['show', gpu, swap, 'frame=1', 'frame=121']
    need([msg for msg, _ in events[:-1]] == start + ['hide', 'released'] + start
         and events[-1][0].startswith('presented=480 period='), 'unexpected surface lifecycle')
    restored = events[len(start) + 2:]
    elapsed = restored[3][1] - restored[0][1]
    need(0 <= elapsed.total_seconds() < 10, 'invalid resume interval')
    return '\n'.join(['pid=' + pid, *tail]), round(elapsed.total_seconds()*1000)


def times(text, fmt=37, images=4):
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    rows = [line.split('DevPresent: ', 1)[1] for line in text.splitlines()
            if 'DevPresent: ' in line and line.split()[2] == pid]
    need(len(rows) == 43 and rows[0] == 'gpu=Mali-G710 target=1080x2292' and
         rows[1] == f'swap=1080x2292 format={fmt} images={images}', 'unexpected render path')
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


def gray_ramp(data, fmt):
    need(len(data) == 1080*2400*3, 'wrong capture resolution')
    need(fmt in (4, 37, 43, 44, 50, 64), 'unsupported ramp format')
    measured = []
    for i, level in enumerate((.02, .10, .25, .50, .75)):
        # All test levels are above the linear toe of the sRGB transfer curve.
        encoded = 1.055 * level**(1/2.4) - .055 if fmt in (43, 50) else level
        expected = round(encoded*255)
        x = 140+200*i
        values = [data[3*(row*1080+col)+c] for row in range(872, 888)
                  for col in range(x-8, x+8) for c in range(3)]
        measured.append(int(median(values)))
        need(max(abs(v-expected) for v in values) <= 8,
             f'gray {level}: expected {expected}, observed {min(values)}..{max(values)}')
    return measured


def stats(values):
    p95 = sorted(values)[math.ceil(0.95*len(values))-1]
    return dict(n=len(values), median_us=median(values), p95_us=p95, max_us=max(values),
                short_5ms=sum(v < 5000 for v in values), long_25ms=sum(v > 25000 for v in values),
                long_50ms=sum(v > 50000 for v in values))


def main(paths, interrupted=False, fmt=37, images=4, gray=False, wake=False, swipe=False):
    combined = [[], []]
    for path in paths:
        log = (path/'render.log').read_text()
        timeline = log
        if wake or swipe:
            wake_states(log, swipe)
        if interrupted or wake or swipe:
            timeline, ms = resume(log, fmt, images)
            print(path.name, 'show_to_first_return_ms', ms)
        period, first, groups = times(timeline, fmt, images)
        rss, = re.findall(r'^VmRSS:\s+(\d+) kB$', log, re.M)
        data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path/'frame.jpeg',
                                       '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
        frame(data)
        if gray:
            print(path.name, 'gray', gray_ramp(data, fmt))
        print(path.name, 'period_ns', period, 'first_return_us', first, 'rss_kib', rss)
        for pool, block in zip(combined, groups):
            pool.extend(block)
    for title, values in zip(['FIFO', 'FIFO+VSync'], combined):
        print(title, stats(values))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--format', type=int, default=37)
    parser.add_argument("--images", type=int, choices=[3, 4], default=4)
    parser.add_argument('--gray', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--wake', action='store_true', help='verify power states and resume')
    parser.add_argument('--swipe', action='store_true', help='require lock screen swipe without relaunch')
    parser.add_argument('paths', type=Path, nargs='+')
    args = parser.parse_args()
    main(args.paths, args.resume, args.format, args.images, args.gray, args.wake, args.swipe)
