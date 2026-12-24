"""Check the silent bordered PlayerView fixture against display screenshots."""
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from .check_ijk import check, require
else:
    from check_ijk import check, require


def edges(rgb):
    require(len(rgb) == 2400 * 1080 * 3, 'unexpected landscape RGB size')

    def pixel(x, y):
        i = (y * 2400 + x) * 3
        return rgb[i:i+3]

    samples = range(140, 940)
    counts = [sum(min(pixel(x, y)) >= 220 for y in samples) for x in (252, 2147)]
    counts += [sum(min(pixel(x, y)) >= 220 for x in range(800, 1600)) for y in (12, 1067)]
    counts.append(sum(max(pixel(120, y) + pixel(2280, y)) <= 30 for y in samples))
    require(min(counts) >= 760, f'clipped or shifted frame {counts}')
    return counts


def verify(folder):
    log = (folder/'run.log').read_text()
    print(check(log, True))
    expected = ['1080, height: 2400', '2400, height: 1080', '2400, height: 1080']
    for prefix in ['process: display', 'success: snapshot']:
        require(re.findall('^'+prefix+r'.*width: (.*)$', log, re.M) == expected, prefix)
    for n, dims in enumerate(['1080x2400', '2400x1080', '2400x1080'], 1):
        file = folder/f'{n}.jpeg'
        size = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height',
                                        '-of', 'csv=p=0:s=x', file], text=True).strip()
        require(size == dims, f'{file} {size}')
        if n > 1:
            rgb = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', file, '-pix_fmt', 'rgb24',
                                           '-f', 'rawvideo', '-'])
            print(file, size, edges(rgb))


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
