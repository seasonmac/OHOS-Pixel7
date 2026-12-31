"""Convert two read-only HDC listings into an image comparison manifest."""
import argparse
import json
from pathlib import Path
import re
import stat

ICU = '/system/usr/ohos_icu/icudt72l.dat'


def parse(hashes, attrs):
    files = {}
    for line in hashes.splitlines():
        match = re.fullmatch(r'([a-f0-9]{64})  (/.+)', line)
        if match:
            value, path = match.groups()
            if path in files:
                raise ValueError('duplicate digest '+path)
            files[path] = value
    if not hashes.rstrip().endswith('END_INVENTORY') or not attrs.rstrip().endswith('DONE'):
        raise ValueError('truncated device listing')
    modes = {stat.filemode(kind | i): oct(kind | i) for i in range(4096)
             for kind in (stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK)}
    entries = {}
    for line in attrs.splitlines()[:-1]:
        mode, _, uid, gid, label, size, _, _, tail = line.split(None, 8)
        path, _, target = tail.partition(' -> ')
        if (not re.fullmatch(r'/(system|vendor)(/[A-Za-z0-9_.+@:=,-]+)*', path)
                or '..' in Path(path).parts or path in entries):
            raise ValueError(path)
        item = dict(mode=modes[mode], uid=int(uid), gid=int(gid), label=label)
        if mode.startswith('-'):
            item['sha256'] = files.pop(path)
        elif mode.startswith('l'):
            if not target or int(size) != len(target.encode()):
                raise ValueError(path)
            item['target'] = target
        entries[path] = item
    if files or not {'/system','/vendor',ICU} <= entries.keys():
        raise ValueError('incomplete inventory')
    runtime = entries.pop(ICU)
    return dict(entries=entries, runtime_mounts={ICU:runtime})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('hashes', type=Path)
    parser.add_argument('attrs', type=Path)
    args = parser.parse_args()
    doc = parse(args.hashes.read_text(), args.attrs.read_text())
    print(json.dumps(doc, sort_keys=True, separators=(',', ':')))
