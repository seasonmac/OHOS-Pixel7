"""Require repeated in-scan identification before using samples up to next prepare."""
from match268 import assign,sample,changes
from collections import defaultdict,Counter
from pathlib import Path
import sys,csv,math
def extend(rows,ids,reads,low,high,guard):
    left=defaultdict(Counter);right=defaultdict(set)
    def window(i,strict):
        _,prep,at,start,end,buf=rows[i]
        if i+1 in rows:
            stop=rows[i+1][1]
            end=min(end,stop) if strict else stop
        return [r for r in reads if start-low+guard<r[0]<=r[1]<end-high-guard]
    for i in ids:
        if i not in rows:continue
        for r in window(i,True):
            buf=rows[i][-1]
            left[buf][r[2]]+=1
            right[r[2]].add(buf)
    out=dict.fromkeys(ids)
    for i in ids:
        if i not in rows:continue
        buf=rows[i][-1]
        if len(left[buf])!=1:continue
        ino,n=next(iter(left[buf].items()))
        if n<3 or len(right[ino])!=1:continue
        group=window(i,False)
        if group and all(r[2:]==group[0][2:] and r[2]==ino for r in group):
            out[i]=group[0]
    return out
def bounds(vals):
    # Across a gap, different endpoints prove at least one changed sample,
    # but not a particular time or two simultaneously changing regions.
    known=[v for v in vals if v]
    confirmed=sum(sum(x!=y for x,y in zip(a,b))>=2 for a,b in zip(known,known[1:]))
    possible=sum(not a or not b or a!=b for a,b in zip(vals,vals[1:]))
    return confirmed,possible
def stats(path):
    steps=sample(path,extend)
    with path.with_suffix('.bound.csv').open() as f:
        rows=list(csv.DictReader(f))
    from ast import literal_eval
    vals=[literal_eval(r['hashes']) if r['hashes'] else None for r in rows]
    lower,upper=bounds(vals)
    dt=steps[-1][0]-steps[0][0]
    ok=[t for t,k in steps if k in ('base','change')]
    diff=[b-a for a,b in zip(ok,ok[1:])]
    return [dt,len(steps)-1,lower,upper,len(steps)-1-sum(x=='change' for _,x in steps),diff]
def display(key,parts):
    dt,n,l,u,miss=map(sum,zip(*(r[:5] for r in parts)))
    g=sorted(v for r in parts for v in r[5])
    print(key,'panel/low/high',*[round(1e6*k/dt,3) for k in (n,l,u)],'counts',n,l,u,'not_confirmed',miss,'proxyP95/max',*[round(v/1000,3) for v in ([g[math.ceil(.95*len(g))-1],g[-1]] if g else [])])
if __name__=='__main__':
    agg=defaultdict(list)
    for folder in sys.argv[1:]:
        d=Path(folder)
        for p in sorted(d.glob('*.trace')):
            v=stats(p)
            case=d.name[-3:][int(p.stem)//2] if d.name.startswith('B') else d.name
            display(d.name+'/'+p.stem,[v]);agg[case].append(v)
    for k,v in agg.items():display('total'+k,v)
