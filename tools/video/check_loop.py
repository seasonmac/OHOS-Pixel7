"""Verify five wake cycles followed by five minutes of foreground playback."""
import argparse
from datetime import datetime
from pathlib import Path
import re

if __package__:
    from .check import check_image, require
    from .check_wake import verify
else:
    from check import check_image, require
    from check_wake import verify


def check_events(history, samples):
    """Match every capture to the ordered log and check progress between samples."""
    require('failed' not in history, 'player error')
    lines = history.splitlines()
    first = lines.index(samples[0])
    cursor = first
    for sample in samples:
        cursor = lines.index(sample, cursor) + 1
    wraps, gaps = 0, []
    previous = None
    for line in lines[first:cursor]:
        event = re.search(r'DevVideo: position=(\d+)$', line)
        require(event is not None, 'playback interrupted')
        pos = int(event[1])
        stamp = datetime.strptime(line.split()[1], '%H:%M:%S.%f')
        if previous is not None:
            gap = (stamp - last).total_seconds() % 86400
            require(0 < gap <= 2, 'playback callback gap')
            gaps.append(gap)
            if pos == 0 and previous in (23, 24):
                wraps += 1
            else:
                require(pos == previous + 1 and pos <= 24, 'position discontinuity')
        last, previous = stamp, pos
    require(wraps >= 12, 'missing loops')
    return wraps, max(gaps)


def check_loop(path, stream='H264'):
    verify(path, stream)
    return playback_segment(path, stream)


def playback_segment(path, stream='H264'):
    """Inspect only the final foreground segment, even when a prior wake failed."""
    wake = (path/'run.log').read_text()
    boot = wake.splitlines()[0]
    require(wake.splitlines().count(boot) == 2 and wake.rstrip().endswith('released'), 'boot or release')
    anchor = wake.split('sample 5 playing ')[-1]
    last = float(anchor.splitlines()[0])
    fields = dict(item.split('=') for item in anchor.splitlines()[1].split())
    app, codec = int(fields['app']), int(fields['codec'])
    require(fields['focus'] == fields['id'] and fields['state'] == 'AWAKE', 'missing foreground')
    previous = int(re.search(rf'\s{app}\s+\d+ I .*DevVideo: position=(\d+)', anchor)[1])
    log = (path/'loop.log').read_text()
    header, *samples = log.split('capture=')
    require(header.splitlines() == [f'pid={app} codec={codec}', boot], 'playback identity changed')
    require(len(samples) == 31 and log.rstrip().endswith('DONE') and 'playback failed' not in log,
            'incomplete playback')
    rates, colors, memory = [], set(), []
    checkpoints = []
    elapsed = 0
    for i, block in enumerate(samples, 1):
        name, clock, _, interrupts, *_ = block.splitlines()
        require(name == f'loop-{i}' and 'success: snapshot display' in block, 'missing image')
        require(f'DEC Normal, {stream} Encoded Stream' in block and ' -> /dev/video6' in block,
                'missing hardware route')
        require(re.search(rf'\s{codec}\s+\d+ I .*PantherMFC decoded \d+ 1920x1080', block), 'decoder')
        event = re.search(rf'\s{app}\s+\d+ I .*DevVideo: position=(\d+)', block)
        require(event and int(event[1]) <= 24, 'missing position')
        checkpoints.append(next(line for line in block.splitlines() if event[0] in line))
        pos = int(event[1])
        stamp = float(clock.split()[0])
        dt = stamp - last
        require(0 < dt <= 5 if i == 1 else 10 <= dt <= 15, 'sample gap')
        step = (pos - previous) % 24
        require(abs(step - dt) <= 2, 'unexpected progress')
        require(interrupts.endswith('MFC-0'), 'missing MFC interrupts')
        irq = sum(map(int, interrupts.split()[1:9]))
        if i == 1:
            start = stamp
        else:
            rates.append((irq - prior_irq) / dt)
            require(27 <= rates[-1] <= 33, 'unexpected MFC IRQ rate')
            elapsed += step
        rss = tuple(map(int, re.findall(r'^VmRSS:\s+(\d+) kB', block, re.M)))
        require(len(rss) == 2 and min(rss) > 0, 'missing app or codec RSS')
        memory.append(rss)
        colors.add(check_image(path/f'{name}.jpeg', pos))
        previous, last, prior_irq = pos, stamp, irq
    duration = last - start
    require(duration >= 300 and abs(elapsed - duration) <= 5, 'cumulative progress drift')
    require(len(colors) == 6, 'missing color phases')
    wraps, gap = check_events((path/'events.log').read_text(), checkpoints)
    return dict(wraps=wraps, max_callback_gap=gap, seconds=round(duration, 2), progress=elapsed, images=len(samples),
                irq_hz=(round(min(rates), 2), round(max(rates), 2)),
                rss_kib_start_peak_end=[(v[0], max(v), v[-1]) for v in zip(*memory)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--stream', choices=['H264', 'HEVC'], default='H264')
    args = parser.parse_args()
    print(check_loop(args.path, args.stream))
