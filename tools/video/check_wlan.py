"""Validate a gateway-gated IJK run. Media transport is phone loopback."""
from pathlib import Path
import re
import sys


def check(raw, fixed=False, outage=False):
    def stamp(name):
        value, = re.findall(r'^([0-9.]+) '+name+'$', raw, re.M)
        return float(value)

    times = [stamp(k) for k in ['associated', 'disable', 'down', 'enable', 'reassociated', 'gateway']]
    # Station polls independently every 100 ms plus IPC. Its first connected
    # sample can follow the successful ping even on the same AP.
    if not times[0] <= times[1] <= times[2] <= times[3] <= times[5] or not times[3] <= times[4] <= times[5]+0.5:
        raise ValueError('invalid reconnect timing')
    if not times[1] <= stamp('(?:radio_off|disconnected)') <= times[3]:
        raise ValueError('invalid Wi-Fi transition')
    if '\nsame_ap\n' not in raw or 'restore_failed' in raw or '\nDONE\n' not in raw:
        raise ValueError('incomplete same AP cycle')
    ranges = re.findall(r'^(?:request start=.*|closed offset=.*|pause|resume)$', raw, re.M)
    if ranges != ['request start=0 end=655360', 'pause', 'closed offset=655360',
                  'request start=655360 end=1310720', 'resume', 'closed offset=1310720',
                  'request start=1310720 end=2106646', 'resume', 'closed offset=2106646']:
        raise ValueError('transport did not resume')
    if outage:
        if ('pause\nlistener down\nclosed offset=655360\nlistener up\n'
                'request start=655360 end=1310720\nresume\n' not in raw or
                raw.count('listener down') != 1 or raw.count('listener up') != 1):
            raise ValueError('missing listener outage')
    elif 'listener down' in raw or 'listener up' in raw:
        raise ValueError('unexpected outage')
    samples = 10 if outage else 7
    if [int(n) for n in re.findall(r'^sample=(\d+)$', raw, re.M)] != list(range(1, samples+1)):
        raise ValueError('missing or repeated polling sample')
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    # Only use the final ordered history. Polling above repeats the latest log.
    history = raw.split(f'sample={samples}\n')[-1]
    history = '\n'.join(line for line in history.splitlines() if re.match(r'^\S+\s+\S+\s+'+pid+r'\s+', line))
    states = re.findall(r'LocalIJK state=(\d+)', history)
    if states[:4] != ['0','1','2','4'] or any(s != '4' for s in states[4:]):
        raise ValueError('player did not complete')
    pos = [int(p) for p in re.findall('LocalIJK position=(\\d+) total=24000', history.split('LocalIJK state=2')[-1])]
    if len(pos) < 20 or not 23000 <= pos[-1] <= 24000:
        raise ValueError('playback progress')
    irqs = [sum(map(int, line.split()[1:9])) for line in raw.splitlines() if line.endswith('MFC-0')]
    if len(irqs) != samples or irqs[-1]-irqs[0] < 400 or raw.count('DEC Normal, H264') < 5:
        raise ValueError('missing hardware progress')
    if 'OMX.Exynos.AVC.Decoder SetSurface=0' not in history or 'OES swap=601 1920x1080 DMA-BUF' not in history:
        raise ValueError('missing decoder or rendering')
    phases = re.findall(r'^bytes=(\d+),(\d+),(\d+),255\nedges=800,800,800,800 bars=800 n=800$',raw,re.M)
    for target in [(255,255,0),(255,0,255),(0,255,255)]:
        while phases and any(abs(int(a)-b)>64 for a,b in zip(phases[0],target)):
            phases.pop(0)
        if not phases:
            raise ValueError('late scanout phases')
        phases.pop(0)
    clocks = [int(p) for p in re.findall(r'LocalIJK clock=(\d+)', history)]
    def rollback(samples):
        return max([0] + [a-b for a,b in zip(samples, samples[1:])])
    if fixed and (len(clocks) != len(pos) or rollback(pos) or max(pos[:4]) < 2000):
        raise ValueError('missing raw clock or invalid UI progress')
    snapshots = re.findall(r'LocalIJK clock=(\d+) packets=(\d+) cached=(\d+)', history)
    capped = 0
    if fixed:
        if len(snapshots) != len(pos):
            raise ValueError('missing cache diagnostics')
        previous = None
        for ui, snapshot in zip(pos, snapshots):
            clock, packets, cached = map(int, snapshot)
            if previous != (packets, cached) or not packets or not cached:
                end = clock + cached
            elif clock > end:
                if ui > end:
                    raise ValueError('progress past stale cache')
                capped += 1
            previous = packets, cached
    return dict(capped=capped if fixed else None, raw_rollback_ms=rollback(clocks) if clocks else None,
                gateway_ms=round(1000*(times[-1]-times[3])), rollback_ms=rollback(pos),
                last_ms=pos[-1], irq_delta=irqs[-1]-irqs[0])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--outage', action='store_true')
    parser.add_argument('--fixed', action='store_true')
    parser.add_argument('logs', nargs='+', type=Path)
    args = parser.parse_args()
    for path in args.logs:
        print(path, check(path.read_text(), args.fixed, args.outage))
