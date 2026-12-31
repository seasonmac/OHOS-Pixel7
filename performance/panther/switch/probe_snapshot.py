"""Check two DevProbe mission JPEG pairs before and after a single digit changes."""
import argparse
from pathlib import Path
import subprocess


def decode(path, width):
    size = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                    '-show_entries', 'stream=width,height', '-of', 'csv=p=0',
                                    str(path)], text=True).strip()
    if size != f'{width},{width * 20 // 9}':
        raise ValueError(f'unexpected dimensions: {size}')
    rgb = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path),
                                   '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
    if len(rgb) != width * (width * 20 // 9) * 3:
        raise ValueError(f'unexpected snapshot size: {path}')
    return rgb


def check(before, after, width):
    background = sum(abs(r-16)<10 and abs(g-38)<10 and abs(b-56)<10
                     for r, g, b in zip(*[iter(after)]*3))
    if background < len(after) // 4:
        raise ValueError('expected DevProbe background')
    changed = {i//3 for i, (a, b) in enumerate(zip(before, after)) if abs(a-b)>40}
    scale = 1080 // width
    if len(changed) < 10 or not all(640 <= i % width * scale < 716 and
                                    1610 <= i // width * scale < 1720 for i in changed):
        raise ValueError('missing digit change or unexpected change outside the digit')
    return len(changed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    for suffix, width in [('.jpg', 540), ('_little.jpg', 270)]:
        before, after = [decode(str(p)+suffix, width) for p in (args.before, args.after)]
        print(width, 'changed pixels', check(before, after, width))
