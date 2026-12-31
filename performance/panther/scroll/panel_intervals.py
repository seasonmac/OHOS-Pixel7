"""Measure panel completion intervals, excluding stale DPU ring history."""
import argparse
import json
from pathlib import Path
import re
import statistics
import subprocess


def parse(raw):
    """Correlate overlapping event snapshots with bracketing hardware counts."""
    lines = iter(raw.splitlines())
    times = []
    offsets = []
    previous = []
    end_counts = []
    torn = None
    last_count = 0
    for seq in range(1, 1001):
        header = next(lines, '')
        if header == 'COMPLETE':
            if seq < 3 or next(lines, None) is not None:
                raise ValueError('incomplete capture or extra output')
            break
        match = re.fullmatch(r'SAMPLE (\d+) (\d+)', header)
        if not match or int(match[1]) != seq:
            raise ValueError('missing sample or completion marker')
        lo = int(match[2])
        if lo < last_count:
            raise ValueError('counter reset')
        if seq == 1:
            start = lo
        current = []
        for line in lines:
            match = re.fullmatch(r'END (\d+) (\d+)', line)
            if match:
                last_count = int(match[2])
                if int(match[1]) != seq or last_count < lo:
                    raise ValueError('invalid counter bracket')
                break
            event = re.match(r'<\s*(\d+)\.(\d{6})>\s+DECON_FRAMEDONE\b', line)
            if not event:
                raise ValueError('unexpected event format')
            t = int(event[1])*1000000 + int(event[2])
            if current and t <= current[-1] and not (len(current) == 1 and t < current[0]):
                raise ValueError('duplicate or reversed timestamp')
            current.append(t)
        else:
            raise ValueError('truncated snapshot')
        if not current:
            raise ValueError('empty snapshot')
        # debugfs may overwrite the first slot during a ring read. Only
        # bypass a torn interior sample if both neighbours together prove
        # its entire ordered tail and the newer event at the front.
        if len(current) > 1 and current[0] > current[1]:
            if not previous or torn or current[0] <= current[-1] or last_count == lo:
                raise ValueError('invalid ring wrap')
            torn_lo, torn_hi = lo, last_count
            torn = current
            end_counts.append(last_count)
            continue
        if previous:
            if current[0] not in previous:
                raise ValueError('no overlap between ring snapshots')
            overlap = previous[previous.index(current[0]):]
            if current[:len(overlap)] != overlap:
                raise ValueError('inconsistent ring history')
            if torn:
                merged = previous + current[len(overlap):]
                if torn[0] not in current or torn[1] not in previous:
                    raise ValueError('unconfirmed ring wrap')
                begin = previous.index(torn[1])
                if merged[begin:begin+len(torn)-1] != torn[1:]:
                    raise ValueError('inconsistent torn snapshot')
                # Both observed tail and overwritten head must fit
                # inside the torn sample's counter bracket.
                base = len(times) - len(previous)
                offsets.append((torn_lo - (base + begin + len(torn) - 1),
                                torn_hi - (base + merged.index(torn[0]) + 1)))
                torn = None
            times.extend(current[len(overlap):])
        else:
            times.extend(current)
        offsets.append((lo - len(times), last_count - len(times)))
        previous = current
        end_counts.append(last_count)
    else:
        raise ValueError('too many snapshots')
    if torn:
        raise ValueError('torn final snapshot')
    offset = max(x for x, _ in offsets)
    if offset != min(y for _, y in offsets):
        raise ValueError('counter offset inconsistent or ambiguous')
    # Omit the final read in flight and all events at or before the initial count.
    first = start - offset
    if first < 0 or first >= len(times):
        raise ValueError('incomplete capture window')
    if end_counts[1] == start or end_counts[-1] == end_counts[-2]:
        raise ValueError('no panel progress at capture boundary; check for a stall')
    return times[first:]


def summarize(times, hz):
    if hz not in (60, 90):
        raise ValueError('supply the fixed panel mode, 60 or 90 Hz')
    gaps = [b-a for a, b in zip(times, times[1:])]
    n = len(gaps)
    if n < 30 or min(gaps) <= 0:
        raise ValueError('need at least 30 consecutive positive intervals')
    long_count = sum(gap*hz > 1500000 for gap in gaps)
    return dict(source='DECON_FRAMEDONE', declared_hz=hz, intervals=n,
                span_ms=sum(gaps)/1000, median_ms=statistics.median(gaps)/1000,
                p95_ms=sorted(gaps)[(95*n-1)//100]/1000,
                max_ms=max(gaps)/1000, long_intervals=long_count,
                long_percent=round(100*long_count/n, 3))


def analyze(raw, hz):
    """Only apply a fixed-mode threshold if the same window supports it."""
    lines = raw.splitlines()
    rates = []
    if lines and lines[0].startswith('TE '):
        records = [line for line in lines if line.startswith('TE ')]
        pairs = re.findall(r'^TE (\d+) [^\n]+\nSAMPLE (\d+) ', raw, re.M)
        if len(records) != 21 or pairs != [(str(i), str(i)) for i in range(1, 22)]:
            raise ValueError('incomplete TE capture')
        previous = None
        for i, line in enumerate(records, 1):
            match = re.fullmatch(r'TE (\d+) (\d+\.\d+) (\d+)', line)
            if not match or int(match[1]) != i:
                raise ValueError('invalid TE sample')
            now, count = float(match[2]), int(match[3])
            if previous is not None:
                dt = now - previous[0]
                if dt <= 0 or count < previous[1]:
                    raise ValueError('TE clock or count regressed')
                rates.append((count-previous[1])/dt)
            else:
                start, base = now, count
            previous = now, count
        raw = '\n'.join(line for line in lines if not line.startswith('TE '))
    result = summarize(parse(raw), hz)
    verified = False
    if rates:
        mean = (count-base)/(now-start)
        result['te_hz'] = round(mean, 2)
        verified = abs(mean-hz) <= 2 and all(abs(r-hz) <= 10 for r in rates)
    result['threshold_verified'] = verified
    if not verified:
        result['long_percent'] = result['long_intervals'] = None
    return result


def capture(target, out):
    def shell(command):
        return subprocess.check_output(['hdc', '-t', target, 'shell', command],
                                       text=True, timeout=45).strip()
    if shell('param get ohos.boot.hardware') != 'panther':
        raise ValueError('expected panther')
    boot = shell('cat /proc/sys/kernel/random/boot_id')
    if not re.fullmatch('[0-9a-f-]{36}', boot):
        raise ValueError('missing boot ID')
    raw = shell("""set -e
cd /sys/kernel/debug/dri/0/crtc-0
for i in $(seq 1 21); do
  read up rest < /proc/uptime
  echo TE "$i" "$up" $(cat te_count)
  read count < frame_done_count
  echo SAMPLE "$i" "$count"
  grep DECON_FRAMEDONE event
  read count < frame_done_count
  echo END "$i" "$count"
  sleep 0.2
done
echo COMPLETE""")
    if shell('cat /proc/sys/kernel/random/boot_id') != boot:
        raise ValueError('boot changed')
    if not re.search(r'\nEND 21 \d+\nCOMPLETE\Z', raw) or raw.count('SAMPLE ') != 21:
        raise ValueError('expected all 21 samples')
    with out.open('x') as f:
        f.write(raw+'\n')
    return boot


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('trace', type=Path)
    cli.add_argument('--hz', type=int, required=True, choices=(60, 90))
    cli.add_argument('--target', help='capture a new trace via HDC before analysis')
    opts = cli.parse_args()
    boot = capture(opts.target, opts.trace) if opts.target else None
    result = analyze(opts.trace.read_text(), opts.hz)
    if boot:
        result['boot_id'] = boot
    print(json.dumps(result, indent=2))
