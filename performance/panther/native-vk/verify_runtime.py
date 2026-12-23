"""Validate the Panther cold start, task switch and playback run."""
from pathlib import Path
import re
import sys
from verify import validate
from verify_system import check as system_check

FIELDS = ('frames', 'submitted', 'fallback', 'lost', 'yuvTextures', 'dmaTextures',
          'bitmapUploads', 'gpuCaptures', 'captureFallback', 'captureFailed')

def counters(report):
    rows = []
    for line in report.splitlines():
        if line.startswith('Panther RSUniRender screen'):
            values = dict(re.findall(r'(\w+)=(\d+)\b', line))
            if not all(key in values for key in FIELDS):
                raise ValueError('missing RS counter')
            rows.append({key: int(values[key]) for key in FIELDS})
    if not rows:
        raise ValueError('no RS output')
    return rows

def check(rows):
    previous = dict.fromkeys(FIELDS, 0)
    for row in rows:
        if row['frames'] != row['submitted'] or not row['frames']:
            raise ValueError('incomplete submission')
        if any(row[k] < previous[k] for k in FIELDS):
            raise ValueError('counter reset')
        for k in ('fallback', 'lost', 'bitmapUploads', 'captureFailed', 'captureFallback'):
            if row[k]:
                raise ValueError(k)
        previous = row

def verify(folder):
    def read(name):
        return (folder / name).read_text(errors='replace')
    system_check(read('check'), Path(__file__).with_name('tested.sha256').read_text())
    start, launch = counters(read('launch'))
    cards, = counters(read('cardcheck'))
    before, = counters(read('check'))
    end, = counters(read('end'))
    check([start, launch, cards, before, end])
    pid = re.search(r'(?m)^\d+$', read('launch'))
    if not pid or pid.group() != read('end').splitlines()[0]:
        raise ValueError('RS PID changed')
    trace = read('launch.trace')
    if validate(trace) != launch['frames'] - start['frames']:
        raise ValueError('launch trace coverage')
    textures = [line for line in trace.splitlines() if 'PantherVK texture ' in line]
    if not textures or len(textures) != launch['dmaTextures'] - start['dmaTextures'] or any(
            'PantherVK texture rc=0 1080x2400 pitch=4352 fmt=12' not in line for line in textures):
        raise ValueError('cold launch import')
    if cards['gpuCaptures'] <= launch['gpuCaptures'] or end['yuvTextures'] <= before['yuvTextures']:
        raise ValueError('capture or playback not exercised')
    positions = re.findall(r"position \['(\d+)'\]", read('play'))
    if len(positions) < 2 or int(positions[-1]) - int(positions[0]) < 10000:
        raise ValueError('short playback')
    return end

if __name__ == '__main__':
    print(verify(Path(sys.argv[1])))
