"""Count only adjacent completions with observed changes in at least two body zones."""
import csv,sys,math
from pathlib import Path
from ast import literal_eval
from collections import Counter,defaultdict
def measure(ts,vals):
    if len(ts)!=len(vals) or len(ts)<2 or any(b<=a for a,b in zip(ts,ts[1:])):raise ValueError('time')
    out=Counter(duration=ts[-1]-ts[0],panel=len(ts)-1)
    times=[]
    for i,(x,y) in enumerate(zip(vals,vals[1:]),1):
        if not x or not y:out['unknown']+=1;continue
        assert len(x)==len(y)==3
        n=sum(a!=b for a,b in zip(x,y))
        if n>=2:times.append(ts[i])
        elif n==1:out['one']+=1
        else:out['same']+=1
    out['changes']=len(times)
    out['leading']=times[0]-ts[0] if times else 0
    out['trailing']=ts[-1]-times[-1] if times else ts[-1]-ts[0]
    out['spans']=[b-a for a,b in zip(times,times[1:])]
    assert sum(out['spans'])+out['trailing']+out['leading']==out['duration']
    return out
def show(label,group):
    g=sorted(x for r in group for x in r['spans'])
    c=Counter()
    for r in group:c.update({k:v for k,v in r.items() if k!='spans'})
    assert c['panel']==sum(c[k] for k in ('changes','same','one','unknown'))
    print(label,len(group),*[c[k] for k in ('panel','changes','same','one','unknown')],*[round(c[k]*1e6/c['duration'],3) for k in ('panel','changes')],*[v/1000 for v in ([g[math.ceil(.95*len(g))-1],max(g)] if g else [])],sum(v>60000 for v in g),max(max(r['leading'],r['trailing']) for r in group)/1000)
if __name__=='__main__':
    print('group gestures panel changed same one unknown panelRate confirmedRate p95ms maxms over60 max_edge_ms')
    groups=defaultdict(list)
    for name in sys.argv[1:]:
        d=Path(name);parts=defaultdict(list)
        for p in sorted(d.glob('*.bound.csv')):
            i=int(p.name.split('.')[0])
            with p.open() as f:rows=list(csv.DictReader(f))
            r=measure([int(v['irq_us']) for v in rows],[literal_eval(v['hashes']) if v['hashes'] else None for v in rows])
            case=d.name[-3:][i//2] if d.name.startswith('B') else 'settings'
            show(f'{d.name}/{i}',[r])
            parts[case].append(r);groups[case].append(r)
        for k,v in parts.items():show(d.name+'_'+k,v)
    for k,v in sorted(groups.items()):show('total_'+k,v)
