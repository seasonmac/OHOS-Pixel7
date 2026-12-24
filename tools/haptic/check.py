"""Require both DevProbe acknowledgement and a measured CS40L26 pulse."""
import re
import sys


def check(log):
    if not log.rstrip().endswith('\nDONE') or not re.search(
            r'DevProbe: pulse request 160 ms\n[^\n]*DevProbe: pulse accepted\n', log):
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
    print('CS40L26 active ms', check(sys.stdin.read()))
