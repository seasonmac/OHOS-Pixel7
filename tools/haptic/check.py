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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cancel', action='store_true')
    print('CS40L26 active ms', check(sys.stdin.read(), parser.parse_args().cancel))
