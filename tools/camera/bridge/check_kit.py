"""Cross-check a single foreground CameraKit session with its producer."""
import argparse
from pathlib import Path
import re


def verify(text, synthetic=False, display=False, live=False, stream=False):
    if sum((display, live, stream)) > 1:
        raise ValueError('incompatible surface modes')
    synthetic = synthetic or display
    lines = text.splitlines()
    kind = 'synthetic' if synthetic else 'cp2a'
    control = [s for s in lines if s.startswith(('kit_ready=', 'publish=', 'remove=', 'app_failed=',
               'hdf_camera=', 'synthetic_reaped=', 'cp2a_reaped='))]
    absent = 'hdf_camera=0 total=13'
    if control != [absent, 'kit_ready=' + kind, absent, 'publish=0', 'hdf_camera=1 total=14',
                   kind + '_reaped=1', 'remove=0', absent, absent]:
        raise ValueError('incomplete host lifecycle')
    ids = [s.split('=', 1)[1] for s in lines if s.startswith('kit_app_pid=')]
    if len(ids) != 1 or not re.fullmatch('[1-9][0-9]*', ids[0]):
        raise ValueError('missing or ambiguous app PID')
    app = []
    for line in lines:
        if 'KitProbe:' not in line:
            continue
        match = re.fullmatch(r'\S+\s+\S+\s+(\d+)\s+\d+\s+I\s+\S*/KitProbe: (.*)', line)
        if not match or match[1] != ids[0]:
            raise ValueError('unrelated KitProbe output')
        app.append(match[2])
    counts = [8, 8]
    if stream:
        prefix = 'synthetic_command=4 camera=' if synthetic else 'bridge transfer='
        counts = [sum(row.startswith(f'{prefix}{side} ') for row in lines) for side in range(2)]
        if not all(24 <= n < 120 for n in counts):
            raise ValueError('stream stopped too early or hit frame limit')
    sides = [side for side in range(2) for _ in range(counts[side])]
    if synthetic:
        if any(s.startswith(('hwl ', 'bridge transfer=')) for s in lines):
            raise ValueError('mixed producer')
        markers = [s for s in lines if s.startswith('synthetic_display ')]
        if display:
            if markers != [f'synthetic_display camera={n // 8} frame={n % 8 + 1} pattern=gray4' for n in range(16)]:
                raise ValueError('missing or reordered display frames')
        elif markers:
            raise ValueError('unexpected display markers')
        if stream:
            commands = [f'synthetic_command={op} camera={side} step={step}' for side in range(2)
                        for step, op in enumerate([1, 3] + [4] * counts[side] + [2])]
            if [row for row in lines if row.startswith('synthetic_command=')] != commands:
                raise ValueError('bad stream commands')
        stamps = [(side, 1000000000 + side * (120 if stream else 8) + n)
                  for side in range(2) for n in range(counts[side])]
    else:
        if any(s.startswith('synthetic_') for s in lines) or lines.count('hwl exit=0') != 1:
            raise ValueError('wrong producer or worker failure')
        stamps = [(int(i), int(ns)) for i, ns in re.findall(
            r'^hwl frame id=([01]) count=1 timestamp_ns=([1-9][0-9]*) ready=1 error=0 flush=0$', text, re.M)]
        transfers = [s for s in lines if s.startswith('bridge transfer=')]
        if transfers != [f'bridge transfer={side} rc=0' for side in sides]:
            raise ValueError('incomplete transfer')
    if len(stamps) != len(sides) or any(side != sides[n] or not 0 < ns < 2**53 or (n and ns <= stamps[n-1][1])
                                for n, (side, ns) in enumerate(stamps)):
        raise ValueError('invalid source stamps')
    expected = []
    for side in range(2):
        expected.extend(f'{step}={side}' for step in ('receiver', 'input', 'opened', 'commit', 'start'))
        if stream:
            stopped = False
            index = 0
            for _, ns in (pair for pair in stamps if pair[0] == side):
                row = app[len(expected)] if len(expected) < len(app) else ''
                if row.startswith('stopping='):
                    if stopped or index < 24 or row != f'stopping={side} released={index}':
                        raise ValueError('unexpected stop')
                    expected.append(row)
                    stopped = True
                expected.append(f'stamp={side} index={index} ns={ns}')
                index += 1
            if not stopped:
                expected.append(f'stopping={side} released={index}')
            expected.append(f'drained={side} ended=1 released={index}')
            expected.append(f'side={side} frames={index} errors=0')
            continue
        if live:
            expected.extend([f'live={side} began=1 ended=1', f'display_side={side} errors=0'])
            continue
        if display:
            for frame in (1, 8):
                surface = app[len(expected)] if len(app) > len(expected) else ''
                pattern = rf'surface={side} frame={frame} score=16 transform={6 + side} ended={int(frame == 8)}'
                if not re.fullmatch(pattern + r' x=[0-9]+ y=[0-9]+', surface):
                    raise ValueError('window content mismatch: '+surface)
                expected.append(surface)
            expected.append(f'display_side={side} errors=0')
            continue
        expected.extend(f'stamp={side} index={i} ns={stamps[8*side+i][1]}' for i in range(8))
        expected.append(f'side={side} frames=8 errors=0')
    if app != expected + ['completed=2']:
        raise ValueError('app events or frame timestamps do not match')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--synthetic', action='store_true')
    group.add_argument('--display', action='store_true')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--stream', action='store_true')
    args = parser.parse_args()
    verify(args.log.read_text(), args.synthetic, args.display, args.live, args.stream)
    if args.live:
        print('KIT_SURFACE_CALLBACKS_OK source=' + ('synthetic' if args.synthetic else 'cp2a'))
        raise SystemExit(0)
    if args.display:
        print('KIT_DISPLAY_OK source=synthetic')
        raise SystemExit(0)
    print('KIT_TIMESTAMPS_OK source=' + ('synthetic' if args.synthetic else 'cp2a'))
