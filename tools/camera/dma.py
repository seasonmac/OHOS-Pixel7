"""Check three complete LWIS import cycles recorded by run.sh dma."""
from pathlib import Path
import re
import sys
from uuid import UUID


def check(text):
    rows = iter(text.splitlines())

    def take(pattern):
        row = next(rows, '')
        match = re.fullmatch(pattern, row)
        if not match:
            raise ValueError(f'unexpected camera probe row: {row!r}')
        return match.groups()

    take(r'FileTransfer finish, .*')
    digest, = take(r'([a-f0-9]{64})  /data/local/tmp/camlist\.[a-zA-Z0-9]{8}/dma')
    boot, = take(r'([a-f0-9-]{36})')
    UUID(boot)
    pid, = take(r'([1-9]\d*)')
    nodes = {}
    for _ in range(3):
        for fmt, stride, minimum in (('NV12',1280,1382400), ('RGBA8',5120,3686400)):
            size, = take(f'format={fmt} width=1280 height=720 stride={stride} bytes=([0-9]+)')
            if int(size) < minimum:
                raise ValueError('short allocation')
            for name in ('csi','g3aa','itp','mcsc'):
                info = take(f'node={name} '+r'id=(\d+) type=2 blocks=([1-9]\d*) clocks=([1-9]\d*) '
                            r'import=0 valid=1 release=0 idle=1 close=0')
                if nodes.setdefault(name, info) != info:
                    raise ValueError('LWIS topology changed')
            take(f'format_end={fmt} unref=0')
        take('rc=0')
    take(pid)
    take(boot)
    if list(rows) or len({info[0] for info in nodes.values()}) != 4:
        raise ValueError('duplicate device or unexpected trailing data')
    return dict(boot=boot, service=pid, sha256=digest, imports=24, nodes=nodes)


if __name__ == '__main__':
    print(check(Path(sys.argv[1]).read_text()))
