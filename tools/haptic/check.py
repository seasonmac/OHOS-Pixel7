"""Require both DevProbe acknowledgement and a measured CS40L26 pulse."""
import argparse
import re
import sys


def check(log, cancel=False):
    request, result = (800, 'cancelled') if cancel else (160, 'accepted')
    if not log.rstrip().endswith('\nDONE') or not re.search(
            rf'DevProbe: pulse request {request} ms\n[^\n]*DevProbe: pulse {result}\n', log):
        raise ValueError('no successful DevProbe request')
    samples = re.findall(r'^state (\d+\.\d+) (\d+)$', log, re.M)
    if [v for _, v in samples] != ['0', '1', '0']:
        raise ValueError('expected a single idle to active to idle transition')
    t0, on, off = [float(t) for t, _ in samples]
    duration = round((off-on)*1000)
    if on < t0 or not 80 <= duration <= 250:
        raise ValueError('unexpected pulse duration')
    return duration


def presets(log):
    messages = re.findall(r'DevPreset: (.*)$', log, re.M)
    expected = []
    for name in ['soft', 'hard', 'sharp']:
        expected.extend([name + ' support=true info=true', name + ' accepted'])
    expected.extend(['panther_unknown support=false info=false', 'finished'])
    if messages != expected or not log.rstrip().endswith('\nDONE'):
        raise ValueError('unexpected preset capabilities or requests')
    samples = re.findall(r'^state (\d+\.\d+) (\d+)$', log, re.M)
    if [v for _, v in samples] != ['0', '1', '0', '1', '0', '1', '0']:
        raise ValueError('expected three CS40L26 transitions')
    t = [round(float(s)*1000) for s, _ in samples]
    spans = [t[i+1]-t[i] for i in (1, 3, 5)]
    if (t[0] > t[1] or min(t[3]-t[2], t[5]-t[4]) < 200 or
            any(abs(span-want) > 20 for span, want in zip(spans, (48, 72, 24)))):
        raise ValueError('unexpected preset duration or separation')
    return spans


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--cancel', action='store_true')
    mode.add_argument('--presets', action='store_true')
    args = parser.parse_args()
    log = sys.stdin.read()
    print('CS40L26 active ms', presets(log) if args.presets else check(log, args.cancel))
