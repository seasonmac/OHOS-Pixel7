"""Pair Annex B access unit sizes with MP4 presentation timestamps for the seek fixture."""
import json
from pathlib import Path
import subprocess
import sys


def timeline(packets, sizes):
    if len(packets) != 720 or len(sizes) != 720 or min(sizes) < 1:
        raise ValueError('expected 720 access units')
    pts = [round(float(p['pts_time']) * 1000000) for p in packets]
    expected = [round(i * 1000000 / 30) for i in range(720)]
    if sorted(pts) != expected or pts == expected:
        raise ValueError('expected 30 fps with reordered frames')
    if 'K' not in packets[360]['flags'] or pts[360] != 12000000 or min(pts[360:]) != pts[360]:
        raise ValueError('need a closed GOP at 12 s')
    return list(zip(sizes, pts))


if __name__ == '__main__':
    _, clip, sizes_path = sys.argv
    packets = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'packet=pts_time,flags', '-of', 'json', clip]))['packets']
    path = Path(sizes_path)
    rows = timeline(packets, list(map(int, path.read_text().splitlines())))
    path.write_text(''.join(f'{size} {pts}\n' for size, pts in rows))
