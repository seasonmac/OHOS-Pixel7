"""Measure TE GPIO interrupts with no intervening panel frame completions."""
import json
from pathlib import Path
import re
import sys


def analyze(raw):
    boots = re.findall(r'^[a-f0-9-]{36}$', raw, re.M)
    if len(boots) != 2 or boots[0] != boots[1] or 'restored 90\n' not in raw:
        raise ValueError('boot changed or restore missing')
    runs = re.findall(r'^BEGIN (\d+) (\d+) (\d+)\n(.*?)^END (\d+)$', raw, re.S | re.M)
    if [r[0] for r in runs] != ['90', '60', '90']:
        raise ValueError('missing mode')
    result = []
    irq = None
    for hz, op, clock, lines, end in runs:
        samples = []
        if end != hz or op != '90' or len(lines.splitlines()) != 3:
            raise ValueError('invalid window')
        for line in lines.splitlines():
            fields = line.split()
            if (len(fields) != 17 or fields[0] != 'SAMPLE' or
                    fields[-4:] != ['gpp0', '3', 'Edge', 'exynos-crtc-0']):
                raise ValueError('unexpected IRQ source')
            if irq is not None and irq != fields[4]:
                raise ValueError('IRQ changed')
            irq = fields[4]
            t, te, frames, count = (float(fields[1]), int(fields[2]), int(fields[3]),
                                    sum(map(int, fields[5:13])))
            if samples:
                last, old_te, old_frames, old_count = samples[-1]
                if not 0.95 <= t-last <= 1.2 or frames != old_frames:
                    raise ValueError('not a static one-second interval')
                if (count-old_count)/(t-last) < 55 or abs(count-old_count-te+old_te) > 3:
                    raise ValueError('IRQ gated or counter disagreement')
            samples.append((t, te, frames, count))
        dt = t - samples[0][0]
        rate = (count - samples[0][3])/dt
        result.append(dict(request=int(hz), hs_clock=int(clock), irq_hz=round(rate, 2),
                           te_hz=round((te-samples[0][1])/dt, 2), matched=abs(rate-int(hz)) <= 2))
    return result


def compare(control, cycle):
    results = [analyze(raw) for raw in (control, cycle)]
    if re.search(r'^OP ', control, re.M) or re.findall(r'^OP .*$', cycle, re.M) != [
            'OP 60 at 60', 'OP 90 at 60']:
        raise ValueError('missing or unexpected operating rate transition')
    sequence = ('activeMode: 1080x2400, refreshRate=60\nOP 60 at 60\n'
                'OP 90 at 60\nBEGIN 60 90 ')
    if sequence not in cycle:
        raise ValueError('transition outside 60 Hz window')
    boots = set()
    for raw in (control, cycle):
        boots.update(re.findall(r'^[a-f0-9-]{36}$', raw, re.M))
        if '\nsdc-s6e3fc3-p10\n' not in raw or not raw.rstrip().endswith(
                'activeMode: 1080x2400, refreshRate=90'):
            raise ValueError('panel or final mode')
    if len(boots) != 1 or len({row['hs_clock'] for rows in results for row in rows}) != 1:
        raise ValueError('different boot or DSIM clock')
    return dict(control=results[0], cycle=results[1])


if __name__ == '__main__':
    logs = [Path(arg).read_text() for arg in sys.argv[1:]]
    if len(logs) not in (1, 2):
        raise SystemExit('usage: irq.py CONTROL [CYCLE]')
    print(json.dumps(analyze(logs[0]) if len(logs) == 1 else compare(*logs), indent=2))
