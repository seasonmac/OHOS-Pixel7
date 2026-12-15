"""Validate panel completion identity before comparing adjacent screen samples."""
import csv,hashlib,math,re,sys
from collections import Counter,defaultdict
from pathlib import Path
from dpu253 import merge,chain

def align(irq,done):
    if len(irq)!=len(done) or not irq:raise ValueError('length')
    delta=[b-a for a,b in zip(irq,done)]
    if max(delta)-min(delta)>100:raise ValueError('clock')
    return min(delta),max(delta)
def assign(reads,start,end,guard):
    fits=[r for r in reads if start+guard<r[0]<=r[1]<end-guard]
    return fits[0] if len(fits)==1 else None
def changes(values):
    out=['base']
    for a,b in zip(values,values[1:]):
        if not a or not b:out.append('unknown')
        else:out.append('change' if sum(x!=y for x,y in zip(a,b))>=2 else 'stable')
    return out

def sample(p,extension=None,zones=3):
    raw=p.read_bytes()
    info=raw.decode().splitlines()[:3]
    assert hashlib.sha256(raw).hexdigest()in (p.parent.parent/(p.parent.name+'.log')).read_text()
    s,extra=raw.decode().split('SIGNATURE268\n')
    sig,ring=extra.split('RING268\n')
    ring=ring.removesuffix('DONE274\n')
    assert 'FAIL' not in extra and 'mappings=' in sig and ring.count('SAMPLE ')==15
    h=re.search(r'entries-in-buffer/entries-written: (\d+)/(\d+)',s)
    assert h and h[1]==h[2] and 'LOST ' not in s
    irq=[round(float(v)*1e6) for v in re.findall(r' (\d+\.\d+): irq_handler_entry: irq=337 ',s)]
    lo,hi=[round(float(v)*1e6) for v in re.findall(r' (\d+\.\d+): tracing_mark_write: (?:start274|lifted279)',s)]
    base,last=map(int,info[1:3])
    if last-base!=len(irq):raise ValueError('counter')
    events,index=merge(ring)
    rows={r[0]:r for r in chain(events,index)}
    done={n:t for t,n in index.items()}
    low,high=align(irq,[done[i] for i in range(base+1,last+1)])
    reads=[]
    for line in sig.splitlines():
        if not line.startswith('READ '):continue
        v=line.split()
        t,te,fb,after,te2,dt,end,ino=map(int,v[1:9])
        assert t<=end<=t+dt and len(v)==9+zones and all(re.fullmatch('[0-9a-f]{16}',x) for x in v[9:])
        if fb==after and te==te2 and ino:reads.append((t,end,ino,tuple(v[9:])))
    samples=[];mapping=defaultdict(set)
    for i,t in enumerate(irq,base+1):
        if not lo<=t<=hi:continue
        entry=rows.get(i)
        r=None
        if entry:
            _,prep,commit,start,finish,buf=entry
            stop=min(finish,rows[i+1][1]) if i+1 in rows else finish
            r=assign(reads,start-low,stop-high,30)
            if r:mapping[buf].add(r[2])
        samples.append([i,t,entry[-1] if entry else '',r[2] if r else '',r[3] if r else None])
    bad={b for b,v in mapping.items() if len(v)!=1}
    for row in samples:
        if row[2] in bad:row[-1]=None
    if extension:
        ext=extension(rows,[r[0] for r in samples],reads,low,high,30)
        for row in samples:
            match=ext[row[0]]
            row[3]=match[2] if match else ''
            row[4]=match[3] if match else None
    status=changes([r[-1][:3] if r[-1] else None for r in samples])
    with p.with_suffix('.bound.csv' if extension else '.match.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['count','irq_us','buffer','inode','hashes','step'])
        for row,k in zip(samples,status):w.writerow(row+[k])
    print(p.parent.name,p.stem,'offset',low,high,'read',len(reads),'bad',len(bad),'missing',sum(not r[-1] for r in samples),Counter(status))
    return [(r[1],k) for r,k in zip(samples,status)]
if __name__=='__main__':
    for f in sys.argv[1:]:sample(Path(f))
