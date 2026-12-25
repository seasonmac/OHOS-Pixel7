"""Run with python3 -m tools.video.priority DIR on the 1080p30 DevProbe build."""
import argparse
import json
from pathlib import Path
import re

from .check import check_image, require
from ..graphics.present.check import stats
from ..graphics.present.pacing import check_mask, check_priority


def panel(raw):
    ticks = [float(v) for v in re.findall(r'^SAMPLE (\S+) ', raw, re.M)]
    require(len(ticks) == 36 and all(a < b for a,b in zip(ticks, ticks[1:])), 'samples')
    lo, hi = (round(ticks[i]*1e6) for i in (1, -2))
    pulses = sorted({(int(s+u), int(n)) for s,u,n in re.findall(
        r'^TE (\d+)\.(\d{6}) (\d+)$', raw, re.M) if lo <= int(s+u) <= hi})
    require(len(pulses) >= 2 and pulses[0][0]-lo < 25000 and hi-pulses[-1][0] < 25000 and
            all(y == x+1 and 0 < b-a < 25000 for (a,x),(b,y) in zip(pulses, pulses[1:])), 'TE coverage')
    done = sorted({int(s+u) for s,u in re.findall(
        r'^DONE_US (\d+)\.(\d{6})$', raw, re.M) if lo <= int(s+u) <= hi})
    require(len(done) >= 2 and done[0]-lo < 100000 and hi-done[-1] < 100000, 'display coverage')
    return [b-a for a,b in zip(done, done[1:])], round(1e6*(len(pulses)-1)/(pulses[-1][0]-pulses[0][0]), 2)


def inspect(path, priority):
    log = (path/'render.log').read_text()
    boot, = re.findall(r'^[0-9a-f-]{36}$', log, re.M)
    pid_codec, = re.findall(r'^pid=(\d+) codec=(\d+)$', log, re.M)
    pid, codec = pid_codec
    if priority in ('ff', '3f'):
        rs, = re.findall(r'^RS (\d+)$', log, re.M)
        threads = check_mask(log, priority, 'capture=start', 'capture=end')
    else:
        rs, = re.findall(r'^PRIORITY (\d+) ', log, re.M)
        threads = (check_priority(log, rs, priority),)
    require('released' in (path/'release.log').read_text().splitlines(), 'decoder still active')
    require('playback failed' not in log and log.count('capture=') == 2, 'playback')
    frames = []
    for label, part in zip(('start','end'), log.split('capture=')[1:]):
        block = part.split('FLOOR ')[0]
        lines = block.splitlines()
        require(lines[0] == label and 'DEC Normal, H264 Encoded Stream' in block and
                ' -> /dev/video6' in block and 'success: snapshot display' in block and
                re.search(rf'\s{codec}\s+\d+ I .*PantherMFC decoded \d+ 1920x1080', block), 'MFC')
        pos = int(re.search(rf'\s{pid}\s+\d+ I .*DevVideo: position=(\d+)', block)[1])
        frames.append(dict(time=float(lines[1].split()[0]), irq=sum(map(int, lines[3].split()[1:9])),
                           rss=int(lines[2].split()[1]), pos=pos, color=check_image(path/f'{label}.jpeg',pos)))
    a,b = frames
    elapsed = b['time']-a['time']
    require(8 < elapsed < 15 and abs(b['pos']-a['pos']-elapsed) < 2 and a['color'] != b['color'], 'progress')
    rate = (b['irq']-a['irq'])/elapsed
    require(28 <= rate <= 32, 'interrupt rate')
    gaps, hz = panel(log)
    return dict(ids=[boot, rs, *threads, codec], **({"mask" if priority in ("ff","3f") else "priority": priority}), frames=frames, irq_hz=rate,
                te_hz=hz, gaps=gaps, display=stats(gaps))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--mask', action='store_true')
    args = parser.parse_args()
    root = args.root
    a,b = ('ff','3f') if args.mask else (120,110)
    runs = [inspect(root/f'{i}-{prio}', prio) for i,prio in enumerate((a,b,b,a),1)]
    require(len({tuple(run['ids']) for run in runs}) == 1, 'boot or services changed')
    groups = {p: stats([g for r in runs if r['mask' if args.mask else 'priority'] == p for g in r['gaps']]) for p in (a,b)}
    (root/'summary.json').write_text(json.dumps(dict(runs=runs, groups=groups), indent=2)+'\n')
    print(groups)
