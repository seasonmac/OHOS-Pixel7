"""Correlate panel DCS commands, DSIM queue and physical TE interrupts."""
import json
from pathlib import Path
import re
import statistics
import sys

if __package__:
    from .irq import analyze
else:
    from irq import analyze


def check(ok, why):
    if not ok:
        raise ValueError(why)


def switch(text, hz, irq):
    check(hz in (60,90), 'unknown rate')
    expected = ['0 f0 5a 5a', '0 60 '+('08' if hz == 90 else '00'), '0 f7 0f', '1 f0 a5 a5']
    count, = re.findall(r'^# entries-in-buffer/entries-written: (\d+)/(\d+)', text, re.M)
    events = re.findall(r'^(TE|TX|FIFO|DSIRQ|DSIM) (\d+)\.(\d{6}) (.+)$', text, re.M)
    by_kind = {k: [] for k in ('TE','TX','FIFO','DSIRQ','DSIM')}
    for k, seconds, us, value in events:
        by_kind[k].append((int(seconds+us), value))
    tx, dsim, pending = (by_kind[k] for k in ('TX','DSIM','FIFO'))
    check(count[0] == count[1] == str(len(events)-len(dsim)), 'incomplete trace')
    check([v for _,v in tx] == expected, 'frequency or flush')
    check([v for _,v in dsim] == ['f0','60','f7','f0'], 'controller commands')
    check([v.split()[0] for _,v in pending] == ['1','2','3','4'], 'queue headers')
    for i, ((t,_),(d,_),(q,_)) in enumerate(zip(tx,dsim,pending)):
        # The two timestamp sources are rounded independently to microseconds.
        check(t-10 <= d <= q+10 and t <= q and (not i or pending[i-1][0] <= t), 'packet order')
    end = pending[-1][0]
    interrupts = [t for t,_ in by_kind['DSIRQ'] if t >= end]
    check(interrupts, 'no DSIM interrupt after batch')
    check(all(v == irq for _,v in by_kind['TE']), 'TE IRQ mismatch')
    te = [t for t,_ in by_kind['TE'] if t >= end]
    gaps = [b-a for a,b in zip(te,te[1:])]
    check(len(gaps) >= 20 and min(gaps) > 0, 'short TE capture')
    rate = 1e6*len(gaps)/(te[-1]-te[0])
    return dict(request=hz, first_dsim_irq_us=interrupts[0]-end, n=len(gaps),
                min_us=min(gaps), median_us=statistics.median(gaps), max_us=max(gaps),
                gpio_hz=round(rate,2), matched=abs(rate-hz) <= 2)


def report(raw):
    steady = analyze(raw)
    check('\nsdc-s6e3fc3-p10\n' in raw and '\nTRACE_CLOSED\nrestored 90\n' in raw and
          raw.rstrip().endswith('activeMode: 1080x2400, refreshRate=90\nSuspendDevice is called'),
          'panel or cleanup')
    check(re.findall(r'^ERRORS .*$',raw,re.M) == ['ERRORS 0 0']*5, 'panel errors')
    blocks = re.findall(r'^SWITCH (\d+)\n(.*?)^SWITCH_END \1$',raw,re.M | re.S)
    check([h for h,_ in blocks] == ['60','90','60','90'], 'missing transition')
    irq = re.search(r'^SAMPLE \S+ \d+ \d+ (\d+):',raw,re.M)[1]
    switches = []
    for h,body in blocks:
        check(body.startswith(f'mode={h} rc=0\n'), 'switch returned failure')
        switches.append(switch(body,int(h),irq))
    return dict(switches=switches, steady=steady,
                high_refresh=all(r['matched'] for r in switches+steady) and
                all(abs(r['te_hz']-r['request']) <= 2 for r in steady))


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1]).read_text()), indent=2))
