"""Check OHBili PlayerView logs and actual panel scanout, not rotated screenshots."""
from pathlib import Path
import re
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check(text, fixed):
    require(text.rstrip().endswith('DONE'), 'incomplete')
    require(re.findall(r'^Rotation: (\d+)', text, re.M) == ['0', '1', '1'], 'rotation')
    require(text.count('DisplayRect: [ 0, 0, 2400, 1080 ]') == 2, 'landscape size')
    require(text.count('DEC Normal, H264 Encoded Stream') == 3, 'MFC context')
    counts = [sum(map(int, line.split()[1:9])) for line in text.splitlines() if line.endswith('.MFC-0')]
    require(len(counts) == 3 and counts[0] < counts[1] < counts[2], 'MFC inactive')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    logs = '\n'.join(line for line in text.splitlines() if re.match(r'^\S+\s+\S+\s+'+pid+r'\s+', line))
    for marker in ['GPU=Mali-G710', 'decoder=OMX.Exynos.AVC.Decoder SetSurface=0',
                   'acquired 1920x1080', 'OES swap=1 1080x608 DMA-BUF']:
        require(marker in logs, marker)
    require('failed' not in logs, 'render error')
    ids = re.search(r'SurfaceImage=(\d+) XComponent=(\d+)', logs)
    require(ids and ids[1] != ids[2], 'missing secondary rendering')
    size = '1920x1080' if fixed else '2400x1350'
    for index in (241, 361, 481):
        require(f'OES swap={index} {size} DMA-BUF' in logs, 'unexpected output')
    positions = list(map(int, re.findall(r'LocalIJK position=(\d+) total=24000', logs)))
    require(len(positions) >= 15 and positions[-1] >= 15500 and
            all(a < b for a,b in zip(positions, positions[1:])), 'progress stalled')
    scans = re.findall(r'^edges=(\d+),(\d+),(\d+),(\d+) bars=(\d+) n=800$', text, re.M)
    require(len(scans) == 2, 'missing stable scanout')
    for scan in scans:
        values = list(map(int, scan))
        require(min(values) >= 760 if fixed else max(values) < 40, 'unexpected edge coverage')
    return size, counts, positions[-1], scans


if __name__ == '__main__':
    for file, fixed in zip(sys.argv[1:], (False, True), strict=True):
        print(file, check(Path(file).read_text(), fixed))
