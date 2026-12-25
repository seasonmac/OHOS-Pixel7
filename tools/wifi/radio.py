"""Align one completed USB Wi-Fi cycle with redacted kernel events on the same boot."""
import json
from pathlib import Path
import re
import sys

if __package__:
    from .reconnect import analyze
else:
    from reconnect import analyze


def stages(raw, radio, *, require_same_ap=True, expect_fallback=False):
    row = analyze(raw, require_same_ap=require_same_ap)
    times = {k: float(v) for v, k in re.findall(r'^(\d+\.\d+) (\w+)$', raw, re.M)}
    start = times['enable_request']
    if 'PM: suspend entry' in radio:
        raise ValueError('kernel suspend may offset the uptime and dmesg clocks')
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
    # PFN reports may include other networks. They do not identify the chosen AP.
    def initial(name):
        return [t for t in stamps(name) if opens[0] < t < stops[0]]

    runs = initial('wl_run_escan')
    done = initial('SCAN COMPLETE')
    reported = initial('wl_notify_escan_complete')
    if expect_fallback:
        if (len(runs) != 2 or len(done) != 2 or len(reported) != 2 or
                not runs[0] < done[0] <= reported[0] < runs[1] < done[1] <= reported[1] or
                initial('ESCAN ABORTED') or len(stops) != 1 or
                any(len(stamps(k)) != 2 for k in ('wl_run_escan', 'SCAN COMPLETE', 'wl_notify_escan_complete'))):
            raise ValueError('expected two completed scans before restart')
        row['escan_ms'] = {
            'first': round(1000*(done[0]-runs[0])),
            'gap': round(1000*(runs[1]-done[0])),
            'full': round(1000*(done[1]-runs[1])),
        }
    elif runs or done or reported:
        # A second scan can start just before stop, with notification during teardown.
        teardown = [(t, name) for t, name in events if stops[0] < t < opens[1]
                    and name in ('wl_run_escan', 'SCAN COMPLETE', 'wl_notify_escan_complete', 'ESCAN ABORTED')]
        if (len(runs) == 2 and len(reported) == 1 and reported[0] < runs[1]
                and [name for _, name in teardown] == ['wl_notify_escan_complete']):
            row['second_scan_to_stop_ms'] = round(1000*(stops[0]-runs.pop()))
        if (len(runs) != 1 or len(done) != 1 or len(reported) != 1 or
                not runs[0] < done[0] <= reported[0] or initial('ESCAN ABORTED')):
            raise ValueError('incomplete or ambiguous initial escan')
        row['escan_ms'] = {
            'open_to_run': round(1000*(runs[0]-opens[0])),
            'run_to_complete': round(1000*(done[0]-runs[0])),
            'complete_to_stop': round(1000*(stops[0]-done[0])),
        }
    partial = initial('WLC_E_PFN_PARTIAL_RESULT')
    complete = initial('WLC_E_PFN_SCAN_COMPLETE')
    notify = initial('wl_cfgscan_notify_pfn_complete')
    if partial or complete or notify:
        if (runs or not partial or len(complete) != 1 or len(notify) != 1 or
                not opens[0] < partial[0] <= partial[-1] < complete[0] <= notify[0] < stops[0] or
                initial('ESCAN ABORTED')):
            raise ValueError('incomplete or ambiguous PFN scan')
        row['pfn_ms'] = {
            'open_to_first_result': round(1000*(partial[0]-opens[0])),
            'result_span': round(1000*(partial[-1]-partial[0])),
            'last_result_to_complete': round(1000*(complete[0]-partial[-1])),
            'complete_to_stop': round(1000*(stops[0]-complete[0])),
        }
    row['reopens'] = len(stops)
    row['request_span_ms'] = round(1000*(requests[-1]-requests[0]))
    return row


if __name__ == '__main__':
    radio = Path(sys.argv[1]).read_text()
    for path in sys.argv[2:]:
        print(path, json.dumps(stages(Path(path).read_text(), radio)))
