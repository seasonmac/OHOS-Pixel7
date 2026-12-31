"""Cross-check two bus01 boots and the mounted driver/config hashes."""
import json
from pathlib import Path
import re
import sys


def verify(manifest, logs):
    expected = {path: data['sha256'] for path, data in manifest['entries'].items()}
    if set(expected) != {'/vendor/etc/init/panther.cfg', '/vendor/modules/bcm47765.ko',
                         '/vendor/modules/goodixfp.ko', '/vendor/modules/st21nfc.ko'}:
        raise ValueError('unexpected manifest')
    boots = set()
    for log in logs:
        lines = log.splitlines()
        if not lines or lines[-1] != 'BOUND' or not re.fullmatch('[a-f0-9-]{36}', lines[0]):
            raise ValueError('incomplete device check')
        hashes = {p: h for h, p in re.findall(r'^([0-9a-f]{64})  (/vendor/\S+)$', log, re.M)}
        if hashes != expected or lines.count('live') != 3:
            raise ValueError('driver or config mismatch')
        boots.add(lines[0])
    if len(boots) < 2:
        raise ValueError('need distinct boots')
    return sorted(boots)


if __name__ == '__main__':
    print(verify(json.loads(Path(sys.argv[1]).read_text()), [Path(p).read_text() for p in sys.argv[2:]]))
