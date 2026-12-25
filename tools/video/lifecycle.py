"""Correlate explicit wake launches with window, ability, page and media callbacks."""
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


if __name__ == '__main__':
    path = Path(sys.argv[1])
    for cycle, callbacks in timeline((path/'run.log').read_text(), (path/'lifecycle.log').read_text()):
        print(cycle, ' '.join(f'{name}@{delta}ms' for delta, name in callbacks) or 'no callbacks observed')
