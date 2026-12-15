"""Compare complete swipe windows. Distinguish queueing from execution and sleep."""
import re,sys,csv
from pathlib import Path
from collections import defaultdict
from ast import literal_eval
from direct268 import measure,show
from bound268 import extend
from match280 import sample
from report279 import analyze,us
from trace280 import commands
from trace280 import schedule,ranges
from trace280 import duration

def inspect(p):
    d=p.parent
    tid=(d/'pid').read_text().split()[1]
    worker=(d/'worker').read_text().strip()
    comp=(d/'ids').read_text().split()[0]
    s,g=p.read_text().split('GRAPHIC274\n')
    s=s.split('COMP279\n')[0]
    a,b=[us(t) for t in re.findall(r' (\d+\.\d+): tracing_mark_write: (?:start274|lifted279)',s)]
    mask,=re.findall(r'tracing_mark_write: mode280_0-([57])',s)
    label='split' if mask=='5' else 'default'
    assert s.count('tracing_mark_write: restored280')==1 and (mask=='5')==('011001'[int(p.stem)//2]=='1')
    irq=[us(t) for t in re.findall(r' (\d+\.\d+): irq_handler_entry: irq=337 ',s) if a<=us(t)<=b]
    assert len(irq)>50
    a,b=irq[0],irq[-1]
    cpus={}
    for target in [tid,worker,comp]:
        entries={us(t):int(c) for c,t in re.findall(rf'\[(\d+)\] \S+\s+(\d+\.\d+): sched_switch: .*? next_pid={target} ',s)}
        states=schedule(s,target)
        assert states and states[0][0]<=a+50000 and states[-1][1]>=b-50000
        cpus[target]=[(x,y,entries[x]) for x,y,k in states if k=='run' and a<y and x<b]
        assert cpus[target]
    assert all(core<=int(mask) for x,y,core in cpus[comp])
    waits=[(max(x,a),min(y,b)) for x,y,k in schedule(s,comp) if k=='ready' and x<b and y>a]
    targetCPU={us(t):int(c) for t,c in re.findall(rf' (\d+\.\d+): sched_wakeup: .*? pid={comp} .*?target_cpu=(\d+)',s)}
    for c,t in re.findall(rf'\[(\d+)\] \S+\s+(\d+\.\d+): sched_switch: .*? prev_pid={comp} .*?prev_state=R',s):
        targetCPU[us(t)]=int(c)
    coreWait=defaultdict(int)
    for x,y,k in schedule(s,comp):
        if k!='ready' or y<=a or x>=b:continue
        c=targetCPU[x]
        u,v=max(x,a),min(y,b)
        coreWait[c]+=v-u
        for role,h in [('render',tid),('worker',worker)]:
            coreWait[role]+=duration(u,v,[(l,r) for l,r,core in cpus[h] if core==c])
    assert sum(coreWait[c] for c in range(8))==duration(a,b,waits)
    assert coreWait['render']+coreWait['worker']<=duration(a,b,waits)
    overlaps=[]
    for target in (tid,worker):
        runs=[(l,r) for l,r,_ in cpus[target]]
        overlaps.append(sum(duration(x,y,runs) for x,y in waits))
    ipc=commands('\n'.join(line for line in s.splitlines() if not re.search(r'sys_(enter|exit): NR (29|98)\b',line)),tid)
    sizes=[n for x,n,*_ in ipc if a<=x<b]
    assert sizes
    frames=[y-x for k,x,y in ranges(g,tid) if k=='RenderFrame' and a<=x<b]
    gap,x,y=max((y-x,x,y) for x,y in zip(irq,irq[1:]))
    vals=[int(p.stem),label,len(irq)-1,b-a,gap,duration(a,b,waits),max((v-u for u,v in waits),default=0),*overlaps,duration(x,y,waits),duration(x,y,[(l,r) for l,r,_ in cpus[tid]]),duration(x,y,[(l,r) for l,r,_ in cpus[worker]]),len(sizes),sum(sizes),max(sizes),sum(n>1048576 for n in sizes),sum(v>60000 for v in frames),max(frames),coreWait[6]+coreWait[7],coreWait['render'],coreWait['worker']]
    print('score',*vals)
    return vals

def run(d):
    records=[];groups=defaultdict(list)
    for p in sorted(d.glob('*.mix'),key=lambda p:int(p.stem)):
        analyze(p)
        row=inspect(p)
        records.append(row)
        sample(p,extend)
        with p.with_suffix('.bound.csv').open() as f:rows=list(csv.DictReader(f))
        result=measure([int(r['irq_us']) for r in rows],[literal_eval(r['hashes']) if r['hashes'] else None for r in rows])
        show(p.stem,[result])
        groups[row[1]].append(result)
        groups[row[1]+('Back' if row[0]%2 else 'First')].append(result)
    with (d/'scores.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow('id mode gaps duration peak ready longestReady renderOverlap workerOverlap peakReady peakRender peakWorker calls bytes maxBytes big slow maxRender targetBig sameRender sameWorker'.split())
        w.writerows(records)
    for k,v in groups.items():show(k,v)
if __name__=='__main__':run(Path(sys.argv[1]))
