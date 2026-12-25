"""Verify temporary panther history scan runs and their restoration evidence."""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from .radio import stages
else:
    from radio import stages

STOCK = '6b8be89442af7dbd7be93484d3ba2167ce5ec3f99f9c211d5bbcfa60aca7fd9f'
DELAYED = '5d6caff002ff4b3f2d4d9eadb5fdd73172dc1573d95aeb0271cbfc6bb530572e'
CANDIDATE = '46282208d02d318e4f11b6b9070ece7a74c78145d9b088d0356eb129cde1d44b'


def scan(raw, events, candidate):
    radio = '\n'.join(x for x in events.splitlines() if re.match(r'^\d+\.\d+ ', x))
    row = stages(raw, radio, require_same_ap=False)
    row['same_ap'] = None if 'unknown_ap' in raw.splitlines() else 'same_ap' in raw.splitlines()
    start, = re.findall(r'^([\d.]+) enable_request$', raw, re.M)
    end, = re.findall(r'^([\d.]+) connected$', raw, re.M)
    def times(name):
        return [float(v) for v in re.findall(r'^([\d.]+) '+name+'$', radio, re.M)
                if float(start) < float(v) < float(end)]
    opened = times('dhd_open: ENTER')
    first = times('wl_run_escan')[0]
    auth, = times('WLC_SCB_AUTHORIZE')
    counts = [(float(t), int(n)) for t,n in re.findall(r'^CHANNELS ([\d.]+) (\d+)$', events, re.M)]
    initial, = [n for t,n in counts if opened[0] < t <= first]
    if candidate:
        queued, = [float(t) for t in re.findall(r'^HISTORY ([\d.]+) scan queued$', events, re.M)
                   if float(start) <= float(t) < auth]
        if not 1 <= initial <= 4:
            raise ValueError('history request did not restrict first scan')
        row['queued'] = queued
    row.update(channels=initial, dns_errors=raw.count('dns_error '),
               later_channels=[n for t,n in counts if first < t < auth],
               completed_after_reopen=sum(opened[-1] < t < auth for t in times('SCAN COMPLETE')))
    return row


def analyze(text, expected=CANDIDATE):
    boots = re.findall(r'^[a-f0-9-]{36}$', text, re.M)
    if len(boots) != 2 or boots[0] != boots[-1] or 'UNMOUNT_FAILED' in text:
        raise ValueError('boot or restoration failure')
    original, = re.findall(r'^ORIGINAL (\d+) (\d+)$', text, re.M)
    inode, = re.findall(r'^BOUND (\d+)$', text, re.M)
    trial, stock = re.findall(r'^ONLINE (\d+) (\w+) (\d+)$', text, re.M)
    if (trial[1:] != (expected, inode) or stock[1:] != (STOCK, original[1]) or
            len({original[0],trial[0],stock[0]}) != 3 or
            not text.index(expected) < text.index('BEGIN 1\n') < text.index('END 3\n') <
            text.index('TRIAL_COMPLETE\n') < text.index(STOCK) < text.index('RESTORED\n')):
        raise ValueError('wrong mapping or incomplete recovery')
    blocks = text.split('WakeupDevice is called\n')[1:]
    if len(blocks) != 3:
        raise ValueError('missing cycles')
    rows = []
    for i, block in enumerate(blocks, 1):
        before, part = block.split(f'BEGIN {i}\n')
        raw, events = part.split(f'END {i}\n')
        if not all('Current State: AWAKE' in s for s in (before, events)):
            raise ValueError('screen off')
        row = scan(raw, events, True)
        if expected == DELAYED:
            timers = re.findall(r'^TIMER ([\d.]+) StartSystemTimerScan, scanTime: (\d+)$', events, re.M)
            matched = [v for t,v in timers if abs(float(t)-row['queued']) <= 0.1]
            if matched != ['4']:
                raise ValueError('unverified four-second fallback')
        rows.append(row)
    return dict(boot=boots[0], original=original, trial=trial, restored=stock, cycles=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--delayed', action='store_true')
    args = parser.parse_args()
    root = args.root
    result = analyze((root/'run.log').read_text(), DELAYED if args.delayed else CANDIDATE)
    (root/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    for row in result['cycles']:
        print('same_ap', row['same_ap'], row['channels'], row['escan_ms'], row['phases_ms'], row['connected_ms'])
