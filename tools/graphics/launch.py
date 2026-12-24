"""Separate aa -W process timing from the first WMS callback for the same window."""
import argparse
from datetime import datetime
from pathlib import Path
import re


def ms(start, end):
    def parse(value):
        return datetime.strptime('2000-'+value, '%Y-%m-%d %H:%M:%S.%f')
    value = round((parse(end) - parse(start)).total_seconds()*1000)
    if not 0 <= value <= 10000:
        raise ValueError('invalid timestamp interval')
    return value


def analyze(raw, *, main=False):
    marker = 'page ready' if main else 'BLE initial permission=-1'
    boots = re.findall(r'^[0-9a-f-]{36}$', raw, re.M)
    if len(boots) != 2 or boots[0] != boots[1] or '\nDONE\n' not in raw:
        raise ValueError('boot changed or incomplete run')
    if re.findall(r'^ROUND (\d+)$', raw, re.M) != list('12345'):
        raise ValueError('round count')
    panels = re.findall(r'^PANEL (\d+ \d+)$', raw, re.M)
    if len(panels) != 10 or len(set(panels)) != 1:
        raise ValueError('panel changed')
    rows = []
    pids = set()
    for block in re.split(r'^ROUND \d+$', raw, flags=re.M)[1:]:
        def matches(pattern):
            return re.findall('^'+pattern+'$', block, re.M)
        if matches('StartMode: (.*)') != ['Cold', 'Hot'] or len(matches('start ability successfully[.]')) != 2:
            raise ValueError('incomplete pair')
        if matches('BundleName: (.*)') != ['org.panther.devprobe'] * 2:
            raise ValueError('wrong application')
        (pid, window, rss), (hot_pid, hot_window, hot_rss) = matches(r'FOCUS (\d+) (\d+) VmRSS: (\d+) kB')
        if (pid, window) != (hot_pid, hot_window) or pid in pids:
            raise ValueError('process or window mismatch')
        pids.add(pid)
        start, hot = matches('BEGIN (.*)')
        returned, hot_returned = matches('RETURN (.*)')
        load, = matches(r'(.{18}) +'+pid+r' +\d+ .*DevProbe: load status=0')
        ready, = matches(r'(.{18}) +'+pid+r' +\d+ .*DevProbe: '+marker)
        flush, = matches(r'(.{18}) +'+pid+r' +\d+ .*ArkUi flush first frame messages[.]')
        first, = matches(r'(.{18}) +\d+ +\d+ .*WMSStartupPage: .*FirstFrameCallback come, id: '+window)
        load_ms = ms(start, load)
        page_ms = ms(load, ready)
        ms(ready, flush)
        ms(flush, first)
        ms(first, hot)
        cold_total, hot_total = map(int, matches(r'TotalTime: (\d+)'))
        rows.append(dict(cold=cold_total, hot=hot_total, returned=ms(start, returned),
                         hot_returned=ms(hot, hot_returned), flush=ms(start, flush),
                         load=load_ms, page=page_ms, first=ms(start, first),
                         rss=int(rss), hot_rss=int(hot_rss)))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--main', action='store_true', help='expect the default page instead of BLE')
    args = parser.parse_args()
    for row in analyze(args.log.read_text(), main=args.main):
        print(row)
