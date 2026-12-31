"""Correlate wake actions with window, ability, page and media callbacks."""
from datetime import datetime
from pathlib import Path
import re
import sys


def ms(value):
    t = datetime.strptime(value, '%H:%M:%S.%f')
    return ((t.hour * 60 + t.minute) * 60 + t.second) * 1000 + t.microsecond // 1000


def timeline(run, history):
    apps = set(re.findall(r'^state=\w+ app=(\d+) ', run, re.M))
    if len(apps) != 1:
        raise ValueError('missing or changed app')
    pid = apps.pop()
    events = re.findall(rf'^\S+ (\S+)\s+{pid}\s+\d+ I \S+/(?:DevLife|DevVideo): (?:\[[^\]]+\] )?(.+)$', history, re.M)
    if not any(label == 'hide' for _, label in events):
        raise ValueError('no lifecycle trace')
    windows = re.findall(r'^launch (\d+) (\S+)\n.*?^observed \1 (\S+)$', run, re.M | re.S)
    if [n for n, _, _ in windows] != list('12345'):
        raise ValueError('incomplete launch windows')
    for n, start, end in windows:
        duration = (ms(end) - ms(start)) % 86400000
        if not 6000 <= duration < 20000:
            raise ValueError('invalid observation interval')
        callbacks = []
        for stamp, label in events:
            delta = (ms(stamp) - ms(start)) % 86400000
            if delta <= duration:
                callbacks.append((delta, label))
        yield n, callbacks


def swipe_timings(run, history):
    """Check gesture-only recovery in addition to check_wake's device and image checks."""
    wakes = re.findall(r'^wake (\d+) (\S+) delay=[\d.]+ action=swipe$', run, re.M)
    if [i for i, _ in wakes] != list('12345'):
        raise ValueError('missing swipe markers')
    results = []
    for (n, stamp), (cycle, callbacks) in zip(wakes, timeline(run, history)):
        block = run.split(f'launch {cycle} ', 1)[1].split(f'observed {cycle} ', 1)[0]
        if n != cycle or '\nNo Error\n' not in block or 'start ability' in block or 'Error Code' in block:
            raise ValueError('unexpected action')
        times = {name: t for t, name in callbacks}
        if 'want' in times or 'paused' in times or not {'stage=2', 'show', 'foreground', 'started'} <= times.keys():
            raise ValueError('not a continuous gesture resume')
        if times['show'] > times['started'] or not any(
                t >= times['started'] and name.startswith('position=') for t, name in callbacks):
            raise ValueError('no progress after show')
        delay = (ms(block.splitlines()[0]) - ms(stamp)) % 86400000
        if delay > 10000:
            raise ValueError('wake time mismatch')
        results.append((delay, times['stage=2'], times['show'], times['started']))
    return results


if __name__ == '__main__':
    path = Path(sys.argv[1])
    run, history = (path/'run.log').read_text(), (path/'lifecycle.log').read_text()
    if 'action=swipe' in run:
        print('wake-to-command, command-to-active/show/started (ms)', swipe_timings(run, history))
    for cycle, callbacks in timeline(run, history):
        print(cycle, ' '.join(f'{name}@{delta}ms' for delta, name in callbacks) or 'no callbacks observed')
