"""Align one completed USB Wi-Fi cycle with redacted kernel events on the same boot."""
import json
from pathlib import Path
import re
import sys

if __package__:
    from .reconnect import analyze
else:
    from reconnect import analyze


def stages(raw, radio):
    row = analyze(raw)
    times = {k: float(v) for v, k in re.findall(r'^(\d+\.\d+) (\w+)$', raw, re.M)}
    start = times['enable_request']
    events = []
    for line in radio.splitlines():
        t, name = line.split(' ', 1)
        if start <= float(t) <= times['connected']:
            events.append((float(t), name))
    if [t for t, _ in events] != sorted(t for t, _ in events):
        raise ValueError('out of order events')

    def stamps(name):
        return [t for t, key in events if key == name]

    opens = stamps('dhd_open: ENTER')
    stops = stamps('dhd_stop: ENTER')
    macs = stamps('dhd_set_mac_address')
    auth, = stamps('WLC_SCB_AUTHORIZE')
    requests = stamps('DHCP REQUEST')
    acks = stamps('DHCP ACK')
    if (not stops or len(stops) != len(macs) or len(opens) != len(macs)+1 or
            not requests or not acks or stamps('DHCP NAK')):
        raise ValueError('missing or unexpected driver or DHCP event')
    for i, stop in enumerate(stops):
        if not opens[i] < stop < macs[i] < opens[i+1]:
            raise ValueError('unexpected driver restart order')
    if not opens[-1] < auth <= requests[0] < acks[0] <= times['gateway']:
        raise ValueError('invalid DHCP timeline')
    marks = [start, opens[0], stops[0], opens[-1], auth, requests[0], acks[0], times['connected']]
    names = ['open', 'before_restart', 'restarts', 'authorization', 'to_request', 'to_ack', 'after_ack']
    row['phases_ms'] = {name: round((b-a)*1000) for name, a, b in zip(names, marks, marks[1:])}
    row['reopens'] = len(stops)
    row['request_span_ms'] = round(1000*(requests[-1]-requests[0]))
    return row


if __name__ == '__main__':
    radio = Path(sys.argv[1]).read_text()
    for path in sys.argv[2:]:
        print(path, json.dumps(stages(Path(path).read_text(), radio)))
