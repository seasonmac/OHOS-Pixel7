"""Check isolated FCodec factory, MFC release, Surface samples and presentation times."""
import argparse
from pathlib import Path
import re

if __package__:
    from .check_hevc import decode, evidence
else:
    from check_hevc import decode, evidence


def verify_selection(lines, codec):
    markers = [line for line in lines if line.startswith(('selection ', 'baseline verified'))]

    def selected(kind):
        name = f'OMX.Exynos.{kind.upper()}.Decoder'
        return (rf'selection mime=video/{kind} names=[1-9][0-9]* first={re.escape(name)} '
                rf'found={re.escape(name)} hardware={re.escape(name)} rc=0')

    expected = [r'selection mime=video/hevc names=0 first=- found= hardware= rc=-?[1-9][0-9]*',
                selected('avc'), 'baseline verified', selected('avc' if codec == 'h264' else 'hevc')]
    if len(markers) != len(expected) or any(not re.fullmatch(p, line) for p, line in zip(expected, markers)):
        raise ValueError('missing system baseline or candidate codec selection')


def verify(log, ref, mode, selection=False):
    seek = mode == 'seek'
    codec = 'h264' if mode == 'avc' else 'hevc'
    count = evidence(log, 737 if seek else 720, codec)
    lines = log.splitlines()
    if selection:
        verify_selection(lines, codec)
    required = ['capability', 'started', 'done']
    if codec == 'hevc':
        required.append('main10 rejected')
    if mode != 'buffer':
        required.extend(['surface', 'surface stride=1920 size=3112960 fmt=24 ts=0'])
    if (len(ref) != 720 or any(lines.count(item) != 1 for item in required) or
            any(line.startswith(('fail ', 'error ')) for line in lines)):
        raise ValueError('missing capability, configuration, surface or completion')
    expected = list(range(377)) if seek else list(range(720))
    rows = [line for line in lines if line.startswith(('frame ', 'flush '))]
    if seek:
        match = re.fullmatch(r'flush sent=(\d+) restart=360', rows[377]) if len(rows) > 377 else None
        if not match or not 377 < int(match[1]) < 720:
            raise ValueError('missing in-flight flush')
        rows.pop(377)
        expected.extend(range(360, 720))
    if len(rows) != len(expected):
        raise ValueError('frame count')
    for line, idx in zip(rows, expected):
        pts = round(idx * 1000000 / 30)
        if len(ref[idx]) != 72 or line != f'frame {idx} {pts} {ref[idx].hex()}':
            raise ValueError(f'picture or PTS mismatch at {idx}')
    return count, len(expected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selection', action='store_true')
    parser.add_argument('mode', choices=['surface', 'buffer', 'seek', 'avc'])
    parser.add_argument('clip')
    parser.add_argument('logs', type=Path, nargs='+')
    args = parser.parse_args()
    reference = decode(args.clip, 'h264' if args.mode == 'avc' else 'hevc')
    for path in args.logs:
        irq, frames = verify(path.read_text(), reference, args.mode, args.selection)
        print(path, irq, 'IRQs,', frames, 'pictures and timestamps match')
