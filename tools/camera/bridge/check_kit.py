"""Cross-check a single foreground ImageReceiver session with its producer."""
import argparse
from pathlib import Path
import re


def verify(text, synthetic=False):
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
    if synthetic:
        if any(s.startswith(('hwl ', 'bridge transfer=')) for s in lines):
            raise ValueError('mixed producer')
        stamps = [(n // 8, 1000000000 + n) for n in range(16)]
    else:
        if any(s.startswith('synthetic_') for s in lines) or lines.count('hwl exit=0') != 1:
            raise ValueError('wrong producer or worker failure')
        stamps = [(int(i), int(ns)) for i, ns in re.findall(
            r'^hwl frame id=([01]) count=1 timestamp_ns=([1-9][0-9]*) ready=1 error=0 flush=0$', text, re.M)]
        transfers = [s for s in lines if s.startswith('bridge transfer=')]
        if transfers != [f'bridge transfer={n // 8} rc=0' for n in range(16)]:
            raise ValueError('incomplete transfer')
    if len(stamps) != 16 or any(side != n // 8 or not 0 < ns < 2**53 or (n and ns <= stamps[n-1][1])
                                for n, (side, ns) in enumerate(stamps)):
        raise ValueError('invalid source stamps')
    expected = []
    for side in range(2):
        expected.extend(f'{step}={side}' for step in ('receiver', 'input', 'opened', 'commit', 'start'))
        expected.extend(f'stamp={side} index={i} ns={stamps[8*side+i][1]}' for i in range(8))
        expected.append(f'side={side} frames=8 errors=0')
    if app != expected + ['completed=2']:
        raise ValueError('app events or frame timestamps do not match')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('log', type=Path)
    parser.add_argument('--synthetic', action='store_true')
    args = parser.parse_args()
    verify(args.log.read_text(), args.synthetic)
    print('KIT_TIMESTAMPS_OK source=' + ('synthetic' if args.synthetic else 'cp2a'))
