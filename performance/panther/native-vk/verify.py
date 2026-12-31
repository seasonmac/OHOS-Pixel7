"""Verify a quiescent capture. Start and stop tracing outside frame boundaries."""
from pathlib import Path
import re
import sys

def validate(trace):
    binds = re.findall(r'PantherVK bind rc=(-?\d+) pitch=(\d+)(?: size=(\d+)x(\d+))?',trace)
    flushes = trace.count('RSScreenRenderNodeDrawable Flush')
    submits = trace.count('PantherVK::Submit')
    if not flushes or len(binds)!=flushes or submits!=flushes:
        raise ValueError(f'{len(binds)} binds, {submits} submits, {flushes} screen flushes')
    for rc,pitch,w,h in binds:
        if rc!='0':
            raise ValueError('invalid import')
        if w:
            if not (0<int(w)<=8192 and 0<int(h)<=8192 and
                    int(w)*4<=int(pitch)<=65536 and int(pitch)%4==0):
                raise ValueError('invalid target geometry')
        elif pitch not in ('4320','4352'):
            raise ValueError('unknown legacy pitch')
    for label in ['Panther serialize','Panther worker kind=', 'PantherVK failed','PantherVK device lost']:
        if label in trace:
            raise ValueError(label)
    return flushes

if __name__=='__main__':
    for file in sys.argv[1:]:
        print(file,validate(Path(file).read_text(errors='replace')))
