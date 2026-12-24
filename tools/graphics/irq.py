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


if __name__ == '__main__':
    print(json.dumps(analyze(Path(sys.argv[1]).read_text()), indent=2))
