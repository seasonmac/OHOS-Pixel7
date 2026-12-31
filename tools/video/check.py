"""Cross-check silent AVC or HEVC playback with MFC evidence and the rendered color phases."""
from pathlib import Path
import re
import subprocess
import argparse

COLORS = [(255,0,0), (0,255,0), (0,0,255), (255,255,0), (255,0,255), (0,255,255)]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def phase(rgb):
    require(len(rgb) == 3, 'invalid crop')
    matches = [i for i, color in enumerate(COLORS) if max(abs(a-b) for a,b in zip(rgb,color)) <= 35]
    require(len(matches) == 1, f'unexpected RGB {tuple(rgb)}')
    return matches[0]


def check_image(image, pos):
    pixel = subprocess.check_output(['ffmpeg','-v','error','-i',image,
        '-vf','crop=48:48:120:1180,scale=1:1:flags=area','-pix_fmt','rgb24','-f','rawvideo','-'])
    color = phase(pixel)
    require(color in ((pos//4) % 6, ((pos+1)//4) % 6) or (pos == 24 and color == 5), f'color mismatch at {pos}: {color}')
    return color


def check(path, stream='H264'):
    require(stream in ('HEVC', 'H264'), 'unsupported MFC stream')
    log = (path/'run.log').read_text()
    require(log.rstrip().endswith('DONE') and 'playback failed' not in log, 'incomplete')
    start, *blocks = log.split('capture=')
    pid, codec = re.search(r'pid=(\d+) codec=(\d+)', start).groups()
    require(len(blocks) == 7, 'wrong capture count')
    rows = []
    for i, block in enumerate(blocks, 1):
        lines = block.splitlines()
        require(int(lines[0]) == i and f'DEC Normal, {stream} Encoded Stream' in block and
                ' -> /dev/video6' in block and 'success: snapshot display' in block, 'MFC or image missing')
        uptime = float(lines[1].split()[0])
        irq = sum(map(int, lines[3].split()[1:9]))
        rss = int(lines[2].split()[1])
        require(re.search(rf'\s{codec}\s+\d+ I .*PantherMFC decoded \d+ 1920x1080', block), 'decoder')
        pos = int(re.search(rf'\s{pid}\s+\d+ I .*DevVideo: position=(\d+)', block)[1])
        color = check_image(path/f'{i}.jpeg', pos)
        rows.append((uptime, irq, rss, pos, color))
    validate(rows, log)
    return rows


def validate(rows, log):
    require(len(rows) == 7, 'missing captures')
    require(len({r[4] for r in rows[:6]}) >= 5, 'not enough distinct color phases')
    for a, b in zip(rows, rows[1:]):
        require(b[0] > a[0] and b[1] > a[1] and 1 <= (b[3]-a[3]) % 24 <= 10, 'playback stalled')
    rate = (rows[5][1]-rows[0][1])/(rows[5][0]-rows[0][0])
    require(27 <= rate <= 33, 'unexpected MFC IRQ rate')
    history = log.rsplit('capture=7', 1)[-1]
    require(re.search(r'DevVideo: paused.*?DevVideo: started.*?DevVideo: position=', history, re.S),
            'no progress after foreground')
    require('keep failed' not in log and re.search(r'keep=false.*?keep=true', history, re.S),
            'window keep-screen-on lifecycle failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stream', choices=['H264', 'HEVC'], default='H264')
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    print(check(args.path, args.stream))
