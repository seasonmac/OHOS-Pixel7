"""Account for host scheduling only within serial replies to the composition thread."""
from score280 import analyze,schedule,us,duration,Path,re,sys,csv
from collections import defaultdict

def report(d):
    comp,host=(d/'ids').read_text().split()
    for p in sorted(d.glob('*.mix'),key=lambda p:int(p.stem)):
        rows,waits=analyze(p)
        s=p.read_text().split('COMP279\n')[0]
        a,b=[us(t) for t in re.findall(r' (\d+\.\d+): tracing_mark_write: (?:start274|lifted279)',s)]
        irq=[us(t) for t in re.findall(r' (\d+\.\d+): irq_handler_entry: irq=337 ',s) if a<=us(t)<=b]
        states={t:schedule(s,t) for t in {r[6] for r in rows}}
        ready=[(max(r[3],x),min(r[4],y)) for r in rows for x,y,k in states[r[6]] if k=='ready' and r[3]<y and x<r[4]]
        assert sum(y-x for x,y in ready)==sum(r[10] for r in rows)
        cq=[(x,y) for x,y,k in schedule(s,comp) if k=='ready']
        sleeps=[(r[1],r[2]) for r in waits]
        for x,y in zip(irq,irq[1:]):
            yield [int(p.stem),y-x,duration(x,y,ready),duration(x,y,cq),duration(x,y,sleeps)]
if __name__=='__main__':
    groups=defaultdict(list)
    out=[]
    for d in map(Path,sys.argv[1:]):
        for row in report(d):
            i,gap,*_=row
            key='split' if '011001'[i//2]=='1' else 'default'
            groups[key,gap>25000].append(row)
            out.append(row)
    with (d.parent/'host.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['id','gap','hostReady','compReady','release']);w.writerows(out)
    for k,q in groups.items():
        print(k,len(q),'over5ms',*[sum(r[j]>5000 for r in q) for j in (2,3,4)],'totals',*[sum(r[j] for r in q) for j in (1,2,3,4)])
