"""Correlate panther composer_host syscalls with the launcher DPU capture."""
import json
import math
from pathlib import Path
import re
import statistics
import sys

if __package__:
    from .launcher import parse, require
else:
    from launcher import parse, require


def calls(chunk):
    require(chunk.count('TRACECLOCK local\n') == 1, 'trace clock')
    count, = re.findall(r'^# entries-in-buffer/entries-written: (\d+)/(\d+)', chunk, re.M)
    events = re.findall(r'^T (\d+) (\d+)\.(\d{6}) (.+)$', chunk, re.M)
    require(count[0] == count[1] == str(len(events)) and 'ENDTRACE' in chunk, 'trace loss')
    pending, last, frames = {}, {}, []
    binder = {}
    for tid, sec, us, event in events:
        t = int(sec+us)
        if event.startswith('in '):
            require(tid not in pending, 'nested syscall')
            pending[tid] = dict(op=event[3:], begin=t, fences=[])
        elif event.startswith('out '):
            op = pending.pop(tid, None)
            if not op:  # the call started before tracing
                continue
            require(event[4:] == op['op'].split()[0] and t >= op['begin'], 'syscall order')
            op['end'] = t
            if op['op'] == '29 c0306201':  # BINDER_WRITE_READ
                binder[tid] = t
            if op['op'] == '29 c03864bc':  # DRM_IOCTL_MODE_ATOMIC
                prev = last.get(tid, {})
                op['sleep'] = prev if prev.get('op') == '115' else None
                op['binder_return'] = binder.pop(tid, None)
                frames.append(op)
            last[tid] = op
        elif tid in pending:
            op = pending[tid]
            if event == 'fence start':
                require('waiting' not in op, 'nested fence')
                op['waiting'] = t
            else:
                require(event == 'fence end' and 'waiting' in op, 'fence order')
                op['fences'].append(t-op.pop('waiting'))
    ordered = sorted(frames, key=lambda item: item['begin'])
    for f,g in zip(ordered,ordered[1:]):
        require(f['end'] <= g['begin'], 'overlapping atomic calls')
    return ordered


def stats(values):
    return dict(n=len(values), median=statistics.median(values),
                p95=sorted(values)[math.ceil(len(values)*.95)-1], maximum=max(values))


def analyze(text, mode):
    result = parse(text, mode)
    hosts = re.findall(r'^TRACE (\d+)$', text, re.M)
    require(len(hosts) == 6 and len(set(hosts)) == 1, 'composer host')
    gaps = result['pipeline']['gaps']
    sleep, fences, setup, overrun, details = [], [], [], [], []
    for n, chunk in enumerate(text.split('ROUND ')[1:], 1):
        origin = round(float(chunk.split('BEFORE ')[1].split()[0])*1e6)
        events = sorted({(int(s+u), k) for s,u,k in re.findall(
            r'^< (\d+)\.(\d{6})> +([A-Z_]+)', chunk, re.M)})
        frames = calls(chunk)
        matched = {}
        for stamp, kind in events:
            if kind != 'PREPARE_FB' or not 550000 <= stamp-origin <= 1250000:
                continue
            hits = [i for i,f in enumerate(frames) if f['begin'] <= stamp <= f['end']]
            require(len(hits) == 1 and hits[0] > 0, 'atomic alignment')
            i = hits[0]
            f = frames[i]
            require('waiting' not in f and len(f['fences']) == 1, 'expected one DMA wait')
            fences.extend(f['fences'])
            setup.append(stamp-f['begin'])
            pause = f['sleep']
            if pause:
                sleep.append(pause['end']-pause['begin'])
                overrun.append(pause['end']-frames[i-1]['end']-5600)
            require(not f.get('matched'), 'ambiguous atomic call')
            f['matched'] = True
            matched[stamp] = f
        require(len(matched) >= 2, 'no aligned submissions')
        for gap in gaps:
            if gap['round'] != n or gap['starts'] != 1:
                continue
            a = origin+gap['offset_us']
            te = next(t for t,k in events if t > a and k == 'TE_INTERRUPT')
            require(gap.get('PREPARE_FB') is not None, 'ambiguous preparation')
            stamp = te+gap['PREPARE_FB']
            f = matched[stamp]
            pause = f['sleep']
            binder = f['binder_return']
            details.append(dict(round=n, te_offset=te-origin, entry=f['begin']-te,
                                binder_return=binder-te if binder is not None else None,
                                prepare=stamp-te, fence_us=f['fences'][0],
                                sleep_begin=pause['begin']-te if pause else None,
                                sleep_end=pause['end']-te if pause else None))
    require(sleep, 'no timed waits')
    return dict(host=hosts[0], boot=result['boot'], mode=mode, brightness=result['brightness'],
                te_hz=result['te_hz'], processes=result['processes'], dpu=result['dpu'],
                # The user-space clock read follows syscall exit. The deadline
                # below is an estimate, not a recorded timer expiration.
                sleep_us=stats(sleep), wake_minus_estimated_deadline_us=stats(overrun),
                unclassified_long=len(gaps)-len(details),
                fence_us=stats(fences), entry_to_prepare_us=stats(setup), long=details)


if __name__ == '__main__':
    rows = [analyze((Path(sys.argv[1])/(run+'.log')).read_text(), int(run[1:]))
            for run in ('a90','b60','c90')]
    require(len({(r['host'],r['boot'],r['processes'],r['brightness']) for r in rows}) == 1,
            'series mismatch')
    print(json.dumps(rows, indent=2))
