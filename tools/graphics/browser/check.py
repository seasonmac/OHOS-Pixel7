"""Check one browser process, one WebGL page and three complete draw sequences."""
import json
from math import ceil
from pathlib import Path
import re
import sys


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def analyze(log):
    lines = log.splitlines()
    need(len(lines) >= 3 and lines[-1] == 'DONE' and lines[0] == lines[-2] and
         re.fullmatch(r'[0-9a-f-]{36}', lines[0]), 'boot or cleanup')
    for item in ['ready', 'PASS JS', 'HOME']:
        need(lines.count(item) == 1, item)
    page, = re.findall(r'^RESULT PASS_MALI_WEBGL2_360_(\d+)$', log, re.M)
    first = next(i for i, line in enumerate(lines) if line.startswith('sample '))
    need('redirect' in lines[:first] and 'html' in lines[:first] and
         not {'redirect', 'html'}.intersection(lines[first:]), 'page reloaded')
    need(lines.count('RELAUNCH') + lines.count('AUTO') + lines.count('SWIPE') == 1, 'wake method')
    need('Error Code:' not in log and len(re.findall('^RESULT ', log, re.M)) == 1,
         'browser or GL failed')
    need(re.findall('^StartMode: (.*)$', log, re.M) == ['Cold', 'Hot'], 'unexpected restart')
    need(lines.count('WakeupDevice is called') == 2 and 'Current State: SLEEP' in log, 'no sleep cycle')
    starts = list(map(int, re.findall(r'^TotalTime: (\d+)$', log, re.M)))
    need(len(starts) == 2, 'startup timings')
    focus = re.findall(r'^FOCUS (\d+) (\d+) VmRSS: (\d+) kB$', log, re.M)
    need(len(focus) == 3 and len({pair[:2] for pair in focus}) == 1, 'browser window changed')
    stamps = re.findall(r'^(cold|home_return|wake|complete) (\d+\.\d+)$', log, re.M)
    phases = ['cold', 'home_return', 'wake']
    need([s[0] for s in stamps] == [item for name in phases for item in (name, 'complete')],
         'phase order')
    samples = re.findall(r'^sample (\d+) ([0-9,]+)$', log, re.M)
    need(all(data.endswith(',' + page) for _, data in samples), 'different document')
    samples = [(t, data.rsplit(',', 1)[0]) for t, data in samples]
    partial = []
    if len(samples) == 4 and samples[2][1].startswith('9,'):
        t, record = samples.pop(2)
        _, count = map(int, record.split(','))
        need(count < 120 and int(samples[1][0]) < int(t) < int(samples[2][0]), 'invalid partial')
        partial.append(count)
    need(len(samples) == 3, 'missing sample')
    result = dict(interrupted_frames=partial, auto_wake='AUTO' in lines, pid=int(focus[0][0]), launch_ms=starts)
    if 'SWIPE' in lines:
        need(lines.count('WAKE_LOCK') == 1 and lines.count('No Error') == 1 and
             lines.index('WAKE_LOCK') < lines.index('No Error') < lines.index('SWIPE'), 'missing lock or swipe')
        gesture, = re.findall(r'^gesture (\d+\.\d+)$', log, re.M)
        moment = round(float(gesture) * 1000)
        need(float(stamps[4][1])*1000 < moment < int(samples[2][0]), 'gesture outside wake')
        result['swipe_to_sample_ms'] = int(samples[2][0]) - moment
    for i, (finish, values) in enumerate(samples):
        phase, *points = map(int, values.split(','))
        need(phase == i and len(points) == 120, 'broken series')
        intervals = [b-a for a, b in zip(points, points[1:])]
        need(min(intervals) > 0, 'non-increasing frame times')
        start = round(float(stamps[2*i][1])*1000)
        end = round(float(stamps[2*i+1][1])*1000)
        need(start <= int(finish) <= end + 10, 'sample outside test phase')
        result[phases[i]] = dict(rss_kib=int(focus[i][2]), to_sample_ms=int(finish)-start,
                                 first_callback_us=points[0], n=len(intervals),
                                 p95_us=sorted(intervals)[ceil(.95*len(intervals))-1],
                                 max_us=max(intervals), over_25ms=sum(x > 25000 for x in intervals))
    return result


if __name__ == '__main__':
    for file in sys.argv[1:]:
        print(file, json.dumps(analyze(Path(file).read_text())))
