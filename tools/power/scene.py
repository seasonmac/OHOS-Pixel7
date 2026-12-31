"""Compare foreground display estimates with independent stable HAP samples."""
from datetime import datetime
from math import ceil
from pathlib import Path
import re
from statistics import median
import sys

from tools.power.check_feedback import require
from tools.power.strips import measure


def score(text):
    pattern, raw = measure(text)
    require(pattern == 'scene', 'wrong probe')
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    area = [s for s in text.splitlines() if 'DevProbe: opt area ' in s and s.split()[2] == pid]
    require(area and all(s.endswith('opt area 108 1080 2292') for s in area), 'changed viewport')
    panel = int(re.search(r'^panel=(\d+)$', text, re.M)[1])
    epoch, anchor = re.findall(r'^anchor (\d+) (\S+ \S+)$', text, re.M)[0]
    origin = datetime.strptime('2000-'+anchor, '%Y-%m-%d %H:%M:%S')
    starts = [[] for _ in range(20)]
    for line in text.splitlines():
        if 'DevProbe: opt light ' not in line or line.split()[2] != pid:
            continue
        fields = line.split()
        date = datetime.strptime('2000-'+fields[0]+' '+fields[1], '%Y-%m-%d %H:%M:%S.%f')
        index, elapsed = map(int, line.split('opt light ')[1].split()[:2])
        starts[index].append(int(epoch)+(date-origin).total_seconds()-elapsed/1000)
    require(all(max(g)-min(g) < .08 for g in starts), 'unstable phase times')
    times = list(map(median, starts))
    require(all(2.4 < b-a < 2.7 for a,b in zip(times,times[1:])), 'phase cadence')
    rows, costs = [], []
    for line in text.splitlines():
        if line.startswith('scene '):
            _, stamp, level, local, mean, cost = line.split()
            stamp = int(stamp)/1e6
            require(int(level) == panel and int(cost) > 0 and
                    0 <= float(local) <= 96 and 0 <= float(mean) <= 96, 'invalid frame')
            require(not rows or 0 < stamp-rows[-1][0] < 1.5, 'frame observation gap')
            rows.append((stamp,float(local),float(mean)))
            costs.append(int(cost))
    data = []
    for i, start in enumerate(times[:19]):
        group = [(a,b) for t,a,b in rows if .6 < t-start < 2.4]
        require(len(group) >= (1 if i == 0 else 2), 'missing frame phase '+str(i))
        require(all(max(x)-min(x) < .1 for x in zip(*group)), 'unstable test page '+str(i))
        data.append(tuple(median(x) for x in zip(*group)))
    ref = (raw[0]+raw[-1])/2
    require(abs(raw[0]-raw[-1]) < 1 and max(data[0]) < .1, 'dark reference')
    for i in (1,18):
        require(all(abs(x-(raw[i]-ref)) < (raw[i]-ref)*.1 for x in data[i]), 'white reference')
    observed = [lux-ref for lux in raw[2:18]]
    local = [x-a for x,(a,b) in zip(observed,data[2:18])]
    uniform = [x-b for x,(a,b) in zip(observed,data[2:18])]
    def mae(values):
        return round(sum(map(abs,values))/len(values),3)
    return dict(panel=panel, reference=round(ref,3), samples=len(rows),
                read_p95_us=sorted(costs)[ceil(.95*len(costs))-1],
                raw=mae(observed), global_mean=mae(uniform), weighted=mae(local),
                negative=sum(x+ref < 0 for x in local),
                residuals=[round(x,3) for x in local])


if __name__ == '__main__':
    for name in sys.argv[1:]:
        print(name, score(Path(name).read_text()))
