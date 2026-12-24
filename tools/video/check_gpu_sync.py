"""Accept only fully observed OHBili runs with the requested release mode."""
from pathlib import Path
import argparse
import re
from statistics import median

from tools.video.check_clock import need
from tools.video.check_sink import measure, p95


def blocks(text, mode):
    need(mode in ('finish', 'fence'), 'unknown mode')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    rows = []
    for line in text.splitlines():
        if not re.match(r'^\S+\s+\S+\s+' + pid + r'\s+', line):
            continue
        need(not re.search(r'(release|draw|acquire|DMA import) failed|fence timeout', line), 'render error')
        if 'GPUBlock ' in line:
            match = re.search(r'GPUBlock end=(\d+) exports=(\d+) sync95=(\d+) submit95=(\d+)', line)
            need(match, 'bad timing record')
            end, exported, sync, submit = map(int, match.groups())
            need(end == (len(rows)+1)*120 and 0 < sync <= submit, 'invalid block')
            need(exported == (120 if mode == 'fence' else 0), 'unexpected release path')
            rows.append((sync, submit))
    need(len(rows) in (5, 6), 'missing timing blocks')
    first, last = [tuple(map(int, r)) for r in re.findall(r'^fd_count=\s*(\d+) sync_files=\s*(\d+)$', text, re.M)]
    need(last[0]-first[0] < 10 and last[1]-first[1] < 10, 'possible fd leak')
    return rows, first, last


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['finish','fence'])
    parser.add_argument('logs', type=Path, nargs='+')
    args = parser.parse_args()
    timings, offsets, intervals = [], [], []
    for path in args.logs:
        text = path.read_text()
        rows, first, last = blocks(text, args.mode)
        delta, _, gaps = measure(text)
        print(path, 'fd/sync', first, last, 'sync/submit us', rows)
        # Frame 720 may not have been submitted when logs are collected.
        timings.extend(rows[:5])
        offsets.extend(map(abs, delta))
        intervals.extend(gaps)
    print('blocks', len(timings), 'median_block_p95_us', [median(v) for v in zip(*timings)],
          'abs_offset_p95_ms', round(p95(offsets), 3), 'gap_p95_ms', round(p95(intervals), 3),
          'over_50ms', sum(g > 50 for g in intervals), 'intervals', len(intervals))
