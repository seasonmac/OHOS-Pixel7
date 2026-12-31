"""Verify lock-screen pause, foreground resume and gateway replies during silent 24 s playback."""
import argparse
from pathlib import Path
import re

if __package__:
    from .check import check_image, require
else:
    from check import check_image, require


STEPS = ('before', 'sleep', 'asleep', 'awake', 'resumed', 'playing')


def verify(path, stream='H264'):
    log = (path/'run.log').read_text()
    boots = re.findall(r'^[0-9a-f-]{36}$', log, re.M)
    require(len(boots) == 2 and boots[0] == boots[1], 'boot changed')
    require(log.rstrip().endswith('released') and 'playback failed' not in log, 'incomplete release')
    samples = re.split(r'^sample ', log, flags=re.M)[1:]
    require(len(samples) == 5*len(STEPS), 'incomplete cycles')
    identity = None
    last = 0
    result = []
    for cycle in range(1, 6):
        irq, times, pos, colors = {}, {}, {}, []
        for step in STEPS:
            block = samples.pop(0)
            lines = block.splitlines()
            number, label, stamp = lines[0].split()
            require(int(number) == cycle and step == label and float(stamp) > last, 'phase order')
            times[step] = last = float(stamp)
            fields = dict(item.split('=') for item in lines[1].split())
            current = tuple(int(fields[key]) for key in ('app', 'codec', 'wifi', 'id', 'lock', 'carrier'))
            if identity is None:
                identity = current
            require(current == identity and current[3] != current[4], 'process, window or carrier changed')
            locked = step in ('sleep', 'asleep', 'awake')
            require(fields['state'] == ('SLEEP' if step in ('sleep', 'asleep') else 'AWAKE'), 'power state')
            require(fields['focus'] == fields['lock' if locked else 'id'], 'focus')
            require(lines[2].endswith('MFC-0') and 'num_inst: 1,' in lines[3] and
                    f'DEC Normal, {stream} Encoded Stream' in lines[4], 'decoder state')
            irq[step] = sum(map(int, lines[2].split()[1:9]))
            event = re.search(rf'\s{current[0]}\s+\d+ I .*DevVideo: (paused|position=(\d+))$', lines[5])
            require(event and locked == (event[1] == 'paused'), 'wrong playback state')
            if not locked:
                require('codec-fd' in lines, 'no hardware device')
                pos[step] = int(event[2])
            if step == 'awake':
                require('gateway-ok' in lines, 'gateway unavailable')
            if step in ('resumed', 'playing'):
                require('image-ok' in lines, 'no focused image')
                colors.append(check_image(path/f'{cycle}-{step}.jpeg', pos[step]))
        require(irq['sleep'] == irq['asleep'] == irq['awake'], 'MFC active while locked')
        require(irq['resumed'] > irq['awake'] and 1 <= (pos['resumed']-pos['before']) % 24 <= 5, 'no resume')
        rate = (irq['playing']-irq['resumed'])/(times['playing']-times['resumed'])
        require(26 <= rate <= 35 and 3 <= (pos['playing']-pos['resumed']) % 24 <= 6, 'playback stalled')
        result.append((cycle, tuple(pos.values()), colors, round(rate, 2)))
    return identity, result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--stream', choices=['H264', 'HEVC'], default='H264')
    args = parser.parse_args()
    print(verify(args.path, args.stream))
