"""Verify the complete Panther uinput to ArkUI gesture sequence."""
import argparse
from pathlib import Path
import re
import sys


def check(raw):
    pid, = re.findall(r'^PID (\d+)$', raw, re.M)
    if raw.count('\nDONE\n') != 1 or re.findall(r'^fingerCount:(\d+)$', raw, re.M) != ['2','2','3']*3:
        raise ValueError('missing injection or completion')
    records = re.findall(r'^\S+ \S+ +(\d+) +\d+ \w \S+/DevProbe: (.*)$', raw, re.M)
    if not records or any(p != pid for p, _ in records):
        raise ValueError('missing or mixed app records')
    messages = [m for _, m in records]
    if 'pad area 360 x 764' not in messages or any('error' in m or 'cancel' in m for m in messages):
        raise ValueError('unexpected layout, error or cancellation')
    reports = [m for m in messages if not m.startswith('pad area ')]
    if len(reports) != 18:
        raise ValueError('expected nine gestures with raw touch and recognizer evidence')
    rows = []
    for i in range(9):
        fingers, prefix, expected = [(2, 'pinch scale=', 680/280), (2, 'pinch scale=', 280/680),
                                     (3, 'pan3 dy=', -700/3)][i % 3]
        pair = reports[2*i:2*i+2]
        result, = [m for m in pair if m.startswith(prefix)]
        touch, = [m for m in pair if m.startswith('pad fingers=')]
        match = re.fullmatch(rf'pad fingers={fingers} moves=(\d+) bad=0', touch)
        if not match or int(match[1]) < 5:
            raise ValueError('invalid finger lifecycle or too few moves')
        value = float(result[len(prefix):])
        if not abs(value/expected - 1) <= 0.10:
            raise ValueError('incorrect scale or direction')
        rows.append((fingers, int(match[1]), value))
    return rows


def check_auto(raw):
    pid, = re.findall(r'^PID (\d+)$', raw, re.M)
    if (re.findall(r'^Rotation: (\d+)$', raw, re.M) != list('01100') or
            re.findall(r'^Orientation: (\d+)$', raw, re.M) != list('2251') or
            re.findall(r'sensorType:GRAVITY .*channelSize: (\d+)$', raw, re.M) != list('121') or
            raw.count('\nDONE\n') != 1):
        raise ValueError('incomplete display change or subscription leak')
    records = re.findall(r'^\S+ \S+ +(\d+) +\d+ \w \S+/DevProbe: (.*)$', raw, re.M)
    if any(p != pid for p, _ in records):
        raise ValueError('unexpected process')
    msgs = [msg for _, msg in records]
    start, stop = msgs.index('auto rotation on'), msgs.index('auto rotation off')
    points = [line for line in msgs[start+1:stop] if line.startswith('gravity ')]
    if len(points) < 4 or not all(line.endswith('R0') for line in points[-4:]):
        raise ValueError('missing stable portrait readings')
    for point in points[-4:]:
        x, y, z = map(float, point[8:].split(' · ')[0].split(','))
        if not (8**2 <= x*x + y*y + z*z <= 12**2 and y > 2 * abs(x)):
            raise ValueError('gravity does not indicate upright portrait')
    summary = re.fullmatch(r'gravity stopped samples=(\d+) invalid=0', msgs[-1])
    if not summary or int(summary[1]) < 20:
        raise ValueError('insufficient or invalid sensor data')
    return int(summary[1])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--auto', action='store_true')
    args = parser.parse_args()
    raw = args.log.read_text()
    if args.auto:
        print('Portrait restored, valid samples:', check_auto(raw))
    else:
        for row in check(raw):
            print(*row)
