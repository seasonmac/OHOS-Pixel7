"""Compare panel progress, independent native callback timing and ArkUI completion."""
import argparse
import datetime
import json
from pathlib import Path
import re


def gap_stats(stamps):
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    if len(gaps) != 240 or min(gaps) <= 0:
        raise ValueError('expected 241 strictly increasing timestamps')
    return dict(mean_ms=round(sum(gaps)/240e6, 4), p95_ms=round(sorted(gaps)[227]/1e6, 4),
                max_ms=round(max(gaps)/1e6, 4))


def analyze(raw, hz):
    if 'DONE\n' not in raw or 'vsync-rc=0\n' not in raw or not raw.rstrip().endswith(
            'activeMode: 1080x2400, refreshRate=90') or 'restored 90\n' not in raw:
        raise ValueError('missing completion or mode restoration')
    modes = re.findall(r'^activeMode: 1080x2400, refreshRate=(\d+)$', raw, re.M)
    if modes != ['90', str(hz), '90']:
        raise ValueError('unexpected mode sequence')
    rows = [line.split()[1:] for line in raw.splitlines() if line.startswith('panel ')]
    if len(rows) != 21 or any(len(r) != 7 or r[1] != str(hz) or r[4:] != ['0']*3 for r in rows):
        raise ValueError('incomplete capture, mode change or display error')
    samples = [(float(r[0]), int(r[2]), int(r[3])) for r in rows]
    for (t, te, done), (u, v, w) in zip(samples, samples[1:]):
        if not 0.9 <= u-t <= 1.2 or v < te or w < done:
            raise ValueError('panel sample discontinuity')
    start, end = samples[0], samples[8]
    duration = end[0]-start[0]
    ticks = re.findall(r'^tick (\d+) (\d+)$', raw, re.M)
    if len(ticks) != 241:
        raise ValueError('missing ticks')
    stamps, arrivals = zip(*[(int(s), int(a)) for s, a in ticks])
    if not start[0] - 0.1 <= arrivals[0]/1e9 < arrivals[-1]/1e9 <= end[0]:
        raise ValueError('native sample outside panel window')
    period, = re.findall(r'^period (\d+)$', raw, re.M)
    pair = re.findall(r'^\d+-\d+ ([\d:.]+)\s+(\d+)\s+\d+ .*DevProbe: sweep (start|complete)$', raw, re.M)
    if len(pair) != 2 or [p[2] for p in pair] != ['start','complete'] or pair[0][1] != pair[1][1]:
        raise ValueError('missing matching animation logs')
    focused, = re.findall(r'^devprobe0\s+0\s+(\d+)\s+', raw, re.M)
    if pair[0][1] != focused or end[2] == start[2]:
        raise ValueError('wrong process or no display progress')
    a, b = [datetime.datetime.strptime(p[0], '%H:%M:%S.%f') for p in pair]
    elapsed = ((b-a).total_seconds() % 86400)
    return dict(mode=hz, native_period_ms=int(period)/1e6, timestamp=gap_stats(stamps),
                arrival=gap_stats(arrivals), panel_te_hz=round((end[1]-start[1])/duration, 3),
                panel_done_hz=round((end[2]-start[2])/duration, 3),
                sweep_ms=round(elapsed*1000), callback_in_window=9.5 <= elapsed <= 10.5)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trace', type=Path)
    cli.add_argument('--hz', required=True, type=int, choices=(60, 90))
    args = cli.parse_args()
    result = analyze(args.trace.read_text(), args.hz)
    print(json.dumps(result, indent=2))
    if not result['callback_in_window']:
        raise SystemExit(1)
