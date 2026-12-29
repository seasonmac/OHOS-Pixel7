"""Extract stage times from the device-side cold start samples, without app content."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
import sys

def measure(folder):
    start, stop = map(int, (folder/'start').read_text().split())
    pid = (folder/'pid').read_text().strip()
    stamps = {}
    scripts = []
    for line in (folder/'log').read_text().splitlines():
        if line.split()[2:4] != [pid, pid]:
            continue
        year = datetime.fromtimestamp(start / 1000, timezone(timedelta(hours=8))).year
        t = datetime.strptime(str(year)+'-'+line[:18]+' +0800', '%Y-%m-%d %H:%M:%S.%f %z')
        when = round(t.timestamp()*1000)
        if not start <= when <= stop:
            continue
        for index, key in enumerate(('AppSpawnChild id', 'JsUIAbility call js, name: onCreate',
                                     'JsWindowStage: LoadContent', 'mainPage lifecycle change to onShown',
                                     'ArkUi flush first frame messages')):
            if key in line:
                stamps.setdefault(index, when)
        if 'js_environment300' in line and len(scripts) < 3:
            scripts.append(int(line.split()[-1]))
    if len(stamps) != 5 or len(scripts) != 3:
        raise ValueError(folder)
    freq = [list(map(int, line.split())) for line in (folder/'freq').read_text().splitlines()]
    if not freq or freq[-1][1] != 421000:
        raise ValueError('floor not restored')
    actual = [f[2] for f in freq if f[0] <= stamps[4]]
    return [folder.name, stamps[0]-start, *scripts, *(stamps[i]-stamps[0] for i in range(1, 5)),
            stamps[4]-start, int((folder/'temp').read_text()), len(actual), actual.count(421000)]

if __name__ == '__main__':
    rows = [measure(Path(name)) for name in sorted(sys.argv[1:])]
    out = csv.writer(sys.stdout, lineterminator='\n')
    out.writerow('run,spawn_ms,startup_ms,stage_ms,ability_ms,create_ms,content_ms,shown_ms,frame_ms,command_frame_ms,temp_raw,frequency_samples,low_samples'.split(','))
    out.writerows(rows)
    for group in sorted({r[0][0] for r in rows}):
        values = [r[1:] for r in rows if r[0][0]==group]
        print(group, len(values), [median(x) for x in zip(*values)], file=sys.stderr)
