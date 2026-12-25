"""Validate factory creation only. No camera API or stream claims."""
import re
import sys
from pathlib import Path


def check(log, config=False, lwis=False, binder=False):
    lines = log.splitlines()
    if len(lines) < 10 or not re.fullmatch('[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', lines[0]):
        raise ValueError('missing boot ID')
    if not all(re.fullmatch('[1-9][0-9]*', pid) for pid in lines[1:3]):
        raise ValueError('missing service PIDs')
    isolated = "private" if binder else "absent"
    required = [
        f'hwl isolated uid=65534 binder={isolated} configs={int(config)}',
        'hwl create begin',
        'hwl property ro.board.platform=gs201',
        'hwl property ro.boot.hw.soc.rev=2',
        'hwl create returned nonnull=1',
        'hwl exit=0',
        'RESTORED',
    ]
    if binder:
        required.insert(0, 'hwl binderfs private=1 protocol=8 manager=absent')
    if lwis:
        required.insert(0, 'hwl lwis idle=24 bound=24')
        required.insert(-1, 'hwl lwis idle=24 bound=0')
    if lines[-1:] != required[-1:] or any(line.startswith(('hwl abort', 'libc: Fatal')) for line in lines):
        raise ValueError('factory process failed or device state changed')
    start = 3
    for item in required:
        start = lines.index(item, start) + 1
    if sum(line.startswith('hwl create returned') for line in lines) != 1:
        raise ValueError('unexpected creation count')


if __name__ == '__main__':
    mode = sys.argv[2] if len(sys.argv) > 2 else ''
    check(Path(sys.argv[1]).read_text(), bool(mode), mode in ('--lwis', '--binderfs'), mode == '--binderfs')
