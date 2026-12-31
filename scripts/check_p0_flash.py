"""Compare saved Pixel 7 HDC readbacks with a P0 build, without accessing USB."""
import argparse
import hashlib
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / 'baselines'
ICU = 'system/usr/ohos_icu/icudt72l.dat'


def hashes(path):
    result = {}
    for line in path.read_text().splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (.+)', line)
        if not match or match[2] in result:
            raise ValueError(f'Invalid or duplicate digest in {path}')
        result[match[2]] = match[1]
    return result


def compare(expected, actual, label):
    mismatch = sorted(k for k in expected.keys() | actual.keys()
                      if expected.get(k) != actual.get(k))
    if mismatch:
        raise ValueError(f'{label}: {len(mismatch)} mismatches, including {mismatch[:5]}')
    print(f'{label}: {len(expected)} OK')


def check(images, before, after):
    if (before/'boot-id').read_text().strip() == (after/'boot-id').read_text().strip():
        raise ValueError('Same boot ID before and after flashing')
    manifest = hashes(images/'SHA256SUMS')
    raw = (images/'provenance.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['provenance.json']:
        raise ValueError('Invalid provenance digest')
    parts = {name+'_a': manifest[name+'.img'] for name in ('boot','vbmeta','system','vendor')}
    compare(parts, hashes(after/'partitions'), 'A-slot partitions')
    expected = {'/'+k: v['sha256'] for k,v in json.loads(raw).items()}
    # The mounted ICU data hides the placeholder in the image.
    expected['/'+ICU] = hashes(before/'live.sha256')['/'+ICU]
    live = hashes(after/'live.sha256')
    compare(expected, live, 'Mounted files')
    delta = hashes(BASE/'phone-p0.sha256')
    if len(delta) != 33 or not all('/'+k in live for k in delta):
        raise ValueError('Missing device adaptation')
    print('Device adaptations present: 33')
    loaded = {line.split()[0] for line in (after/'modules').read_text().splitlines()}
    required = set((BASE/'phone162.modules').read_text().split())
    if required != loaded:
        raise ValueError(f'Module differences: {sorted(required ^ loaded)}')
    print(f'Kernel modules: {len(loaded)} OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('images','before','after'):
        parser.add_argument(name, type=Path)
    check(**vars(parser.parse_args()))
