"""Locate screen request delays. A gap includes work other than queue waits."""
from collections import defaultdict
import math
from pathlib import Path
import statistics
import sys
from trace_stats import MARK


def delays(path):
    active={}
    power=defaultdict(list)
    samples=[]
    with path.open(errors='replace') as lines:
        for line in lines:
            m=MARK.search(line)
            if not m or m[3]!='B':
                continue
            tid,t,_,pid,label=m.groups()
            t=float(t)
            key=pid,tid
            if '[UL_POWER]' in label and 'SetPowerStatus' in label:
                power[pid].append(t)
            elif 'RSScreenRenderNodeDrawable::OnDraw[' in label or 'RenderFrame|' in label:
                active.pop(key,None)
            elif 'SetFrameIsRender:1' in label:
                active[key]=t
            elif 'RSScreenRenderNodeDrawable:RequestFrame with colorSpace:' in label and key in active:
                start=active.pop(key)
                if t>=start:
                    samples.append((start,(t-start)*1000,any(start-.2<=stamp<=t for stamp in power[pid])))
    return samples


if __name__=='__main__':
    print('file count median_ms p95_ms max_ms start_s nearby_power_event')
    for name in sys.argv[1:]:
        rows=delays(Path(name))
        if not rows:
            raise ValueError('missing screen requests '+name)
        rows.sort(key=lambda row:row[1])
        xs=[r[1] for r in rows]
        print(name,len(xs),f'{statistics.median(xs):.2f}',f'{xs[math.ceil(.95*len(xs))-1]:.2f}',
              f'{xs[-1]:.2f}',rows[-1][0],rows[-1][2])
