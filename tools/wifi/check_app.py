"""Correlate foreground DevNet HEAD replies with USB station cycles on one boot."""
from pathlib import Path
import json
import re
import sys

if __package__:
    from .reconnect import analyze
else:
    from reconnect import analyze


def measure(raw, app, epoch):
    row = analyze(raw)
    times = {name: round(float(t)*1000) for t, name in
             re.findall(r'^(\d+\.\d+) (\w+)$', raw, re.M)}
    pid, = re.findall(r'^pid=(\d+)$', app, re.M)
    window, = re.findall(r'^devprobe0\s+0\s+' + pid + r'\s+(\d+)\s', app, re.M)
    if re.findall(r'^Focus window: (\d+)$', app, re.M) != [window]:
        raise ValueError('app lacks focus')
    messages = re.findall(r'\s' + pid + r'\s+\d+ [IWE] A01200/DevNet: (.*)', app)
    if messages.count('keep=true') != 1 or any('error' in m or 'hidden' in m or
            'keep failed' in m or 'keep=false' in m for m in messages):
        raise ValueError('incomplete foreground run or network error')
    events = [m for m in messages if m != 'keep=true']
    if epoch < 3 or epoch % 2 == 0 or len(events) != (epoch//2+1)*3-1:
        raise ValueError('missing or extra events')
    previous = 0
    for i, event in enumerate(events):
        generation = (i//3)*2 + (2 if i%3 == 2 else 1)
        if i%3 == 1:
            match = re.fullmatch(fr'reply epoch={generation} attempt=1 start=(\d+) end=(\d+) status=200 .*', event)
            if not match:
                raise ValueError('expected first-attempt HTTP 200')
            start, end = map(int, match.groups())
            if not previous <= start <= end:
                raise ValueError('out-of-order reply')
            previous = end
        else:
            match = re.fullmatch(fr'wifi={generation%2} epoch={generation} t=(\d+)', event)
            if not match or int(match[1]) < previous:
                raise ValueError('invalid Wi-Fi transition')
            previous = int(match[1])
            if generation % 2:
                online = previous
            else:
                offline = previous
    enable = times['enable_request']
    if not times['baseline'] <= offline < enable <= online <= times['connected'] + 2000:
        raise ValueError('app transitions outside cycle')
    return dict(pid=pid, default_ms=online-enable, https_ms=end-enable,
                request_ms=end-start, shell_tcp_ms=row['connected_ms'])


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    rows = [measure((directory/f'cycle{i}.log').read_text(),
                    (directory/f'app{i}.log').read_text(), 2*i+1)
            for i in range(1, int(sys.argv[2])+1)]
    if len({r['pid'] for r in rows}) != 1:
        raise ValueError('missing or changed app PID')
    print(json.dumps(rows, indent=2))
