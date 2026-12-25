"""Compare instrumented RGBA8 and ten-bit SDR after gesture recovery."""
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .check import frame, gray_ramp, need, stats, wake_states
    from .pacing import measured_run, panel_intervals, summarize, verify_floor
else:
    from check import frame, gray_ramp, need, stats, wake_states
    from pacing import measured_run, panel_intervals, summarize, verify_floor


def aggregate(samples, display):
    report = summarize(samples)
    report['display'] = stats(display)
    report['display']['slow_pct'] = round(100 * report['display']['long_25ms'] / len(display), 2)
    for index, stage in enumerate(report['stages'].values()):
        stage['gt_10ms'] = sum(row[index] > 10000 for row in samples)
    return report


def gray_run(path, raw, boot, fmt, early=False):
    wake_states(raw, swipe=True)
    report, rows = measured_run(path, True, 2 if early else 0, boot, True, 4, fmt)
    verify_floor(raw, report, False)
    image = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path/'frame.jpeg',
                                     '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
    frame(image)
    report['gray'] = gray_ramp(image, fmt)
    return report, rows


def compare(root, early=False):
    boot = None
    runs = []
    control, trial = ('64', '64early') if early else ('37', '64')
    groups = {control: ([], []), trial: ([], [])}
    for name in (control+'a', trial+'a', trial+'b', control+'b'):
        path = root/('f' + name)
        key = name[:-1]
        fmt = int(key[:2])
        raw = (path/'render.log').read_text()
        current, = re.findall(r'^[0-9a-f-]{36}$', raw, re.M)
        if boot is None:
            boot = current
        report, rows = gray_run(path, raw, boot, fmt, key == '64early')
        pid, = re.findall(r'^pid=(\d+)$', raw, re.M)
        done, hz = panel_intervals(raw, pid)
        need(59 < hz < 61, 'different refresh rate')
        report.update(te_hz=hz, display=stats(done))
        groups[key][0].extend(rows)
        groups[key][1].extend(done)
        runs.append(report)
    return dict(boot=boot, runs=runs, formats={fmt: aggregate(*data) for fmt, data in groups.items()})


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--early', action='store_true', help='compare normal and overlapped SDR acquisition')
    args = parser.parse_args()
    print(json.dumps(compare(args.root, args.early), indent=2))
