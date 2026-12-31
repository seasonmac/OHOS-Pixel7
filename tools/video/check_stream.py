"""Check byte-range recovery against independent MFC, player and scanout evidence."""
from pathlib import Path
import re
import sys


def check(raw):
    if '\nDONE\n' not in raw or 'SuspendDevice is called' not in raw:
        raise ValueError('incomplete playback')
    events = re.findall(r'^(?:request start=.*|closed offset=.*)$', raw, re.M)
    expected = []
    for start, end in [(0, 655360), (655360, 1310720), (1310720, 2106646)]:
        expected.extend([f'request start={start} end={end}', f'closed offset={end}'])
    if events != expected:
        raise ValueError('missing or incorrect HTTP range')
    pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
    logs = '\n'.join(line for line in raw.splitlines() if re.match(r'^\S+\s+\S+\s+'+pid+r'\s+', line))
    states = re.findall(r'LocalIJK state=(\d+)', logs)
    if states[:4] != ['0', '1', '2', '4'] or any(s != '4' for s in states[4:]):
        raise ValueError('missing EOS or player error')
    irqs = [sum(map(int, line.split()[1:9])) for line in raw.splitlines() if line.endswith('MFC-0')]
    if len(irqs) != 6 or min(b-a for a, b in zip(irqs, irqs[1:])) < 80:
        raise ValueError('decoder stalled')
    if 'OMX.Exynos.AVC.Decoder SetSurface=0' not in logs or raw.count('DEC Normal, H264') < 5:
        raise ValueError('hardware decoder missing')
    if 'OES swap=601 1920x1080 DMA-BUF' not in logs:
        raise ValueError('late frame missing')
    colors = [(0,255,0), (0,0,255), (255,255,0), (255,0,255), (0,255,255)]
    samples = re.findall(r'^bytes=(\d+),(\d+),(\d+),255$', raw, re.M)
    if len(samples) != 5 or raw.count('edges=800,800,800,800 bars=800 n=800') != 5:
        raise ValueError('missing scanout samples')
    for rgb, expected in zip(samples, colors):
        if any(abs(int(a)-b) > 64 for a,b in zip(rgb, expected)):
            raise ValueError('unexpected scanout phase')
    positions = [int(x) for x in re.findall(r'LocalIJK position=(\d+) total=24000', logs)]
    if not positions or not 23000 <= positions[-1] <= 24000:
        raise ValueError('incomplete progress')
    return irqs, positions[-1]


if __name__ == '__main__':
    for log in sys.argv[1:]:
        print(log, check(Path(log).read_text()))
