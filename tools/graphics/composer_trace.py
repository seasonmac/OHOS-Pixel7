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


def ipc_events(chunk):
    sends, receives, schedule = {}, {}, {}
    records = re.findall(r'^I (\d+) (\d+)\.(\d{6}) (send \d+|recv \d+|run|wake)$', chunk, re.M)
    require(bool(records) == ('IPC_V1\n' in chunk), 'IPC capture marker')
    for pid, sec, us, kind in records:
        stamp = int(sec+us)
        if kind.startswith('send '):
            key = kind.split()[1]
            require(key not in sends, 'duplicate Binder ID')
            sends[key] = (pid, stamp)
        elif kind.startswith('recv '):
            receives.setdefault(pid, []).append((stamp, kind.split()[1]))
        else:
            schedule.setdefault(pid, []).append((stamp, kind))
    return len(records), sends, receives, schedule


def dispatch(schedule, begin, end):
    # More than one wakeup may indicate rescheduling unrelated to this wait.
    wakes = [t for t,k in schedule if k == 'wake' and begin <= t <= end]
    if len(wakes) == 1:
        run = next((t for t,k in schedule if k == 'run' and wakes[0] <= t <= end), None)
        if run is not None:
            return wakes[0], run
    return None, None


def calls(chunk):
    require(chunk.count('TRACECLOCK local\n') == 1, 'trace clock')
    count, = re.findall(r'^# entries-in-buffer/entries-written: (\d+)/(\d+)', chunk, re.M)
    events = re.findall(r'^T (\d+) (\d+)\.(\d{6}) (.+)$', chunk, re.M)
    extra, sends, receives, schedule = ipc_events(chunk)
    require(count[0] == count[1] == str(len(events)+extra) and 'ENDTRACE' in chunk, 'trace loss')
    pending, last, frames = {}, {}, []
    binder, requests = {}, {}
    for tid, sec, us, event in events:
        t = int(sec+us)
        if event.startswith('in '):
            require(tid not in pending, 'nested syscall')
            pending[tid] = dict(op=event[3:], begin=t, fences=[])
        elif event.startswith('out '):
            op = pending.pop(tid, None)
            if not op:  # already waiting at capture start
                # Only infer an open Binder read when the same thread actually
                # received a recorded, matched transaction before its first exit.
                early = [(a,k) for a,k in receives.get(tid, []) if a <= t]
                if (tid in last or event != 'out 29' or len(early) != 1
                        or early[0][1] not in sends):
                    continue
                op = dict(begin=0, op='29 c0306201')
            require(event[4:] == op['op'].split()[0] and t >= op['begin'], 'syscall order')
            op['end'] = t
            if op['op'] == '29 c0306201':  # BINDER_WRITE_READ
                binder[tid] = t
                requests.pop(tid, None)
                hits = [(at,key) for at,key in receives.get(tid, []) if op['begin'] <= at <= t]
                if len(hits) == 1 and hits[0][1] in sends:
                    at, key = hits[0]
                    sender, sent = sends[key]
                    require(sent <= at, 'Binder order')
                    wake, run = dispatch(schedule.get(tid, []), sent, at)
                    requests[tid] = dict(sender=sender, send=sent, recv=at, wake=wake, run=run)
                    if not op['begin']:
                        requests[tid]['partial'] = True
            if op['op'] == '29 c03864bc':  # DRM_IOCTL_MODE_ATOMIC
                prev = last.get(tid, {})
                op['sleep'] = prev if prev.get('op') == '115' else None
                op['binder_return'] = binder.pop(tid, None)
                op['request'] = requests.pop(tid, None)
                op['tid'] = tid
                pause = op['sleep']
                if pause:
                    pause['wake'], pause['run'] = dispatch(schedule.get(tid, []), pause['begin'], pause['end'])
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
    affinity = re.findall(r'^AFFINITY_F0 +([0-9 ]+)$', text, re.M)
    allowed = set()
    if affinity:
        require(len(affinity) == 1 and 'AFFINITY_RESTORED\n' in text and mode == 90, 'affinity restore')
        allowed = set(affinity[0].split())
    gaps = result['pipeline']['gaps']
    sleep, fences, setup, overrun, details = [], [], [], [], []
    ipc, queued, resume, senders = [], [], [], set()
    partial_reads = 0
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
            if allowed:
                require(f['tid'] in allowed, 'submission outside affinity trial')
            request = f['request']
            if request:
                partial_reads += int(request.get('partial', False))
                senders.add(request['sender'])
                ipc.append(request['recv']-request['send'])
                if request['run'] is not None:
                    queued.append(request['run']-request['wake'])
            pause = f['sleep']
            if pause:
                if pause['run'] is not None:
                    resume.append(pause['run']-pause['wake'])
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
            if 'IPC_V1' in chunk:
                for name, src in [('ipc', f['request']), ('sleep', pause)]:
                    for key in (('send','recv','wake','run') if name == 'ipc' else ('wake','run')):
                        val = src.get(key) if src else None
                        details[-1][name+'_'+key] = val-te if val is not None else None
    extra = {}
    if 'IPC_V1' in text:
        require(text.count('IPC_V1') == 6 and ipc and queued and resume, 'missing IPC rounds')
        require(len(ipc) == len(fences), 'unpaired Binder transactions')
        extra = dict(affinity_trial=bool(allowed), partial_reads=partial_reads, senders=sorted(senders), send_recv_us=stats(ipc),
                     binder_wake_run_us=stats(queued), sleep_wake_run_us=stats(resume))
    require(sleep, 'no timed waits')
    return dict(**extra, host=hosts[0], boot=result['boot'], mode=mode, brightness=result['brightness'],
                te_hz=result['te_hz'], processes=result['processes'], dpu=result['dpu'],
                # The user-space clock read follows syscall exit. The deadline
                # below is an estimate, not a recorded timer expiration.
                sleep_us=stats(sleep), wake_minus_estimated_deadline_us=stats(overrun),
                unclassified_long=len(gaps)-len(details),
                fence_us=stats(fences), entry_to_prepare_us=stats(setup), long=details)


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    trial = (folder/'b90.log').exists()
    require(trial != (folder/'b60.log').exists(), 'missing or mixed control')
    rows = [analyze((folder/(run+'.log')).read_text(), int(run[1:]))
            for run in ('a90','b90' if trial else 'b60','c90')]
    require([r.get('affinity_trial', False) for r in rows] == [False, trial, False], 'trial order')
    require(len({(r['host'],r['boot'],r['processes'],r['brightness']) for r in rows}) == 1,
            'series mismatch')
    print(json.dumps(rows, indent=2))
