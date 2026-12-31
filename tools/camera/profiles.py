"""Check CP2A panther tuning keys against the LWIS identity probe, offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

APEX_SHA = 'f44ca7d1ecd4e3a27feecc7de34fd075fec0df57c12506806956b170aa10fed8'
TREE = b'type.googleapis.com/apcamera.whitechapel.TuningTreeSet'
# Physical configuration stem, register word, tuning key, file linked to (id,3,8).
PROFILES = (
    ('rear_nagual_normal', '0x08e1', (26, 6, 19), '720p_30fps_video_viewfinder_3p'),
    ('front_dokkaebi_normal', '0x30a1', (28, 3, 12), '1080p_30fps_video_liveshot'),
    ('rear_sandworm_wide', '0x0386', (27, 3, 8), '1080p_30fps_video_viewfinder'),
)


def fields(data):
    """Only length-delimited fields with single-byte tags in these envelopes."""
    pos = 0
    while pos < len(data):
        tag = data[pos]
        pos += 1
        if tag < 10 or tag >= 128 or tag & 7 != 2:
            raise ValueError('unexpected protobuf tag')
        size = 0
        for shift in range(0, 35, 7):
            if pos == len(data):
                raise ValueError('missing length')
            byte = data[pos]
            pos += 1
            size |= (byte & 127) << shift
            if byte < 128:
                break
        else:
            raise ValueError('length overflow')
        if pos + size > len(data):
            raise ValueError('truncated protobuf')
        yield tag >> 3, data[pos:pos+size]
        pos += size


def key(data):
    if data[::2] not in (b'\x08', b'\x08\x10\x18') or len(data) % 2 or max(data) >= 128:
        raise ValueError('invalid CP2A key')
    return tuple(data[1::2])


def tree_key(data):
    (a, raw), (b, envelope) = fields(data)
    (c, name), (d, body) = fields(envelope)
    if (a, b, c, d) != (1, 2, 1, 2) or name != TREE or not body:
        raise ValueError('expected nonempty TuningTreeSet')
    return key(raw)


def inspect(read):
    groups = {}
    for tag, group in fields(read('fallback_map')):
        (first, raw), *links = fields(group)
        primary = key(raw)
        if tag != 1 or first != 1 or primary in groups or any(t != 2 for t, _ in links):
            raise ValueError('invalid fallback group')
        groups[primary] = [key(v) for _, v in links]
    rows = []
    for stem, word, expected, suffix in PROFILES:
        base = tree_key(read(stem))
        mode = stem + '_full_16_9_' + suffix
        profile = tree_key(read(mode))
        target = (expected[0], 3, 8)
        if base != expected[:1] or profile != expected or profile not in groups:
            raise ValueError('profile mismatch ' + stem)
        if target != profile and target not in groups[profile]:
            raise ValueError('missing fallback link ' + stem)
        rows.append(dict(node='/dev/lwis-sensor-' + stem.split('_')[1], word=word,
                         target=list(target), profile=list(profile), mode=mode))
    return rows


def extract(path):
    with path.open('rb') as src:
        digest = hashlib.sha256()
        for chunk in iter(lambda: src.read(1024**2), b''):
            digest.update(chunk)
        if digest.hexdigest() != APEX_SHA:
            raise ValueError('expected CP2A panther camera APEX')
        with zipfile.ZipFile(src) as archive, os.fdopen(os.memfd_create('camera'), 'wb') as img:
            img.write(archive.read('apex_payload.img'))
            img.flush()
            fd = img.fileno()

            def read(name):
                cmd = 'cat /etc/lib64/camera/panther_' + name + '.binarypb'
                return subprocess.check_output(['debugfs', '-R', cmd, f'/proc/self/fd/{fd}'],
                                               pass_fds=(fd,), stderr=subprocess.DEVNULL)
            return inspect(read)


def check(rows, log):
    lines = log.splitlines()
    starts = [i for i, line in enumerate(lines) if line.endswith('/identity')]
    if len(starts) != 1 or len(rows) != len(PROFILES):
        raise ValueError('expected one identity probe')
    probe = starts[0] + 1
    boot, pid = lines[probe:probe+2]
    if not re.fullmatch('[a-f0-9-]{36}', boot) or not pid.isdigit():
        raise ValueError('invalid probe header')
    sample = []
    for row, (stem, word, profile, suffix) in zip(rows, PROFILES):
        sensor = 'sensor-' + stem.split('_')[1]
        if row != dict(node='/dev/lwis-' + sensor, word=word, target=[profile[0], 3, 8],
                       profile=list(profile), mode=stem + '_full_16_9_' + suffix):
            raise ValueError('unexpected mapping ' + stem)
        sample.extend([sensor, 'word=' + word])
    block = [boot, pid] + (sample + ['rc=0']) * 3 + [pid, boot]
    if lines[probe:probe+len(block)] != block:
        raise ValueError('identity rounds, PID or boot mismatch')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='camera APEX or - for JSON on stdin')
    parser.add_argument('--identity', type=Path, help='combined camera probe log')
    args = parser.parse_args()
    rows = (json.load(sys.stdin) if str(args.source) == '-'
            else extract(args.source))
    if args.identity:
        check(rows, args.identity.read_text())
    print(json.dumps(rows, indent=2))
