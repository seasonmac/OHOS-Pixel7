"""Correlate direct display changes with foreground and RenderService scheduler deltas."""
from bound268 import extend
from match268 import sample
from direct268 import measure,show
from collections import defaultdict
from ast import literal_eval
from pathlib import Path
import csv,sys,re
def counters(s,ids):
    v=[tuple(map(int,line.split())) for line in re.findall(r'^THREAD (.*)$',s,re.M)]
    if len(v)!=6 or any(len(x)!=4 for x in v):raise ValueError('samples')
    if [x[0] for x in v[1:3]]!=ids:raise ValueError('process')
    out=[]
    for a,b in zip(v,v[3:]):
        if a[0]!=b[0] or any(x>y for x,y in zip(a,b)):raise ValueError('reset')
        out.extend([b[j]-a[j] for j in (1,2)])
    return out
def observed(ts,vals):
    # Any sampled zone changing is evidence of local motion, even on a sparse page.
    r=measure(ts,vals)
    local=measure(ts,[(v,v,v) if v else None for v in vals])
    assert local['changes']==r['changes']+r['one']
    return r,local
def scan(d):
    ids=list(map(int,(d/'ids').read_text().split()))
    for i in (0,1):
        p=d/f'{i}.trace'
        sample(p,extend)
        s=p.read_text()
        cpu=counters(s,ids)
        with p.with_suffix('.bound.csv').open() as f:rows=list(csv.DictReader(f))
        ts=[int(v['irq_us']) for v in rows]
        vals=[literal_eval(v['hashes']) if v['hashes'] else None for v in rows]
        lo,hi=[round(float(t)*1e6) for t in re.findall(r' (\d+\.\d+): tracing_mark_write: (?:start|end)207',s)]
        r,local=observed(ts,vals)
        show(f'{d.name}/{i}',[r])
        print('window',d.name,i,ts[0]-lo,hi-ts[-1],p.with_suffix('.txt').read_text().splitlines()[0],cpu)
        yield i,r,local,cpu
def run(paths):
    groups=defaultdict(list)
    for d in paths:
        for i,r,local,cpu in scan(d):
            k=re.sub('[0-9]+','',d.name)
            for label in (k,k+str(i)):
                groups[label].append((r,cpu))
                groups[label+'_local'].append((local,cpu))
    print('group gestures panel changed same one unknown panelRate confirmedRate p95ms maxms over60 max_edge_ms')
    for k,g in sorted(groups.items()):
        show('total_'+k,[r for r,c in g])
        print('mean_ms',k,*[round(sum(v)/len(v)/1e6,3) for v in zip(*(c for r,c in g))])
if __name__=='__main__':run(map(Path,sys.argv[1:]))
