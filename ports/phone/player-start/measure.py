"""Compare independent runs from the Pixel 7 launch probe."""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import statistics

EVENTS = ('AppSpawnChild', 'JsUIAbility call js, name: onCreate',
          'JsWindowStage: LoadContent', 'ArkUi flush first frame messages')
TZ = timezone(timedelta(hours=8))


def read(folder):
    start, stop = map(int, (folder / 'start').read_text().split())
    lines = (folder / 'log').read_text(errors='replace').splitlines()
    year = datetime.fromtimestamp(start / 1000, TZ).year
    def when(line):
        dt = datetime.strptime(f'{year}-{line[:18]}', '%Y-%m-%d %H:%M:%S.%f')
        return round(dt.replace(tzinfo=TZ).timestamp() * 1000)
    launches = [s for s in lines if 'AppSpawnChild' in s and start <= when(s) <= stop]
    if len(launches) != 1:
        raise ValueError(f'{folder}: expected one new process')
    pid = launches[0].split()[2]
    markers = EVENTS + (('MainPage' if folder.name.startswith('iq') else 'youku://root')
                        + ' lifecycle change to onShown',)
    numbers = {}
    for line in lines:
        if not re.match(r'^\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} +'+pid+r' +'+pid+' ', line):
            continue
        for key in markers:
            if key in line and key not in numbers and start <= when(line) <= stop:
                numbers[key] = when(line) - start
    return [numbers[k] for k in markers]


def compare(root, groups, count):
    for app in ('iq', 'yk'):
        medians = []
        for group in groups:
            rows = [read(root / f'{app}{group}{i}') for i in range(1, count+1)]
            med = list(map(statistics.median, zip(*rows)))
            medians.append(med)
            print(app, group, 'spawn, create, content, frame, page(ms)', rows, 'median', med)
        if len(medians) > 1 and medians[-1][3] >= medians[0][3]:
            raise SystemExit(f'{app}: no first-frame improvement')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('groups', nargs='+')
    parser.add_argument('-n', type=int, default=5)
    args = parser.parse_args()
    compare(args.root, args.groups, args.n)
