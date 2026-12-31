"""Classify hdr01 user samples by file offsets from verified system binaries."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

from .check import need
from .render_sched import analyze

LIBRARIES = {
    '/system/lib/ld-musl-aarch64.so.1': '720c263698deed832b7ceafbd6cce8bece41bfbcb052aefbc794aab5d69423d3',
    '/system/lib64/libskia_canvaskit.z.so': '4a35f58787aa0592abfc2ab42c98013ff56830ca2cfb236e05226fd43fb9b806',
}


def classify(lib, ip, caller, lr):
    # memcpy and memmove share code. Skia offsets are LR, not the call instruction.
    if lib != 'ld-musl-aarch64.so.1' or not 0x9d7c0 <= ip < 0x9d9fc:
        return 'other'
    if caller == 'libskia_canvaskit.z.so':
        return {0x2b4280: 'upload', 0x403a0c: 'raster'}.get(lr, 'other_copy')
    return 'other_copy'


def samples(raw, owner, tid):
    need(raw.splitlines().count(f'RPROFILE {owner} {tid}') == 1 and
         raw.splitlines().count('RPROFILE_END') == 1, 'incomplete profile')
    window, = re.findall(r'DevPace: window=(\d+),(\d+)', raw)
    lo, hi = map(int, window)
    result = Counter()
    times = []
    for line in raw.splitlines():
        if line.startswith('RPC '):
            _, stamp, lib, pc, caller, lr = line.split()
            times.append(int(stamp))
            if lo <= times[-1] <= hi:
                result[classify(lib, int(pc, 16), caller, int(lr, 16))] += 1
    need(times and times == sorted(times) and times[0] <= lo < hi <= times[-1] and result,
         'profile coverage')
    return result


def compare(root):
    actual = {path: digest for digest, path in (s.split() for s in (root/'libraries.sha256').read_text().splitlines())}
    need(actual == LIBRARIES, 'unknown libc or Skia binary')
    identity = set()
    groups = {'37': Counter(), '64': Counter()}
    for name in ('1-swipe-37', '2-swipe-64', '3-swipe-64', '4-swipe-37'):
        path = root/name
        run = analyze(path)
        identity.add((run['boot'], run['rs'], run['tid']))
        groups[name[-2:]].update(samples((path/'render.log').read_text(), run['rs'], run['tid']))
    need(len(identity) == 1, 'renderer changed')
    return groups


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
