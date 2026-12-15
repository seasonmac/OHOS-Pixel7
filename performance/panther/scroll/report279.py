"""Join paired synchronous composer requests with host scheduling and RS wakes."""
from pathlib import Path
import sys,re,hashlib,csv,math,statistics
from collections import defaultdict,Counter
from trace280 import ranges,schedule
from trace280 import breakdown
def us(t):return round(float(t)*1e6)
def count(x):return len(x),statistics.median(x),sorted(x)[math.ceil(.95*len(x))-1],max(x),sum(x)
def analyze(p):
    d=p.parent
    rs,rt=(d/'pid').read_text().split()
    comp,host=(d/'ids').read_text().split()
    assert hashlib.sha256(p.read_bytes()).hexdigest() in (d.parent/(d.name+'.log')).read_text()
    s,rest=p.read_text().split('COMP279\n')
    c,g=rest.split('GRAPHIC274\n')
    for txt in (s,c,g):
        h=re.search(r'entries-in-buffer/entries-written: (\d+)/(\d+)',txt)
        assert h and h[1]==h[2] and 'LOST ' not in txt
    assert '[mono]' in s and g.endswith('DONE274\n')
    irq=[us(t) for t in re.findall(r' (\d+\.\d+): irq_handler_entry: irq=337 ',s)]
    assert len(irq)==int(s.splitlines()[2])-int(s.splitlines()[1])
    vb=[us(t) for t in re.findall(r' (\d+\.\d+): drm_vblank_event: crtc=0,',s)]
    cr=ranges(c,comp)
    rr=ranges(g,rt)
    commits=[(x,y) for k,x,y in cr if k=='CommitAndGetReleaseFence']
    frames=[(x,y) for k,x,y in cr if k=='ProcessComposerFrame']
    render=[(x,y) for k,x,y in rr if k=='RenderFrame']
    calls=[]
    pending=None
    for src,proc,t,dest,thr,reply,code in re.findall(r'-(\d+)\s+\(\s*(\d+)\).*? (\d+\.\d+): binder_transaction: .*?dest_proc=(\d+) dest_thread=(\d+) reply=(\d).*?code=(\w+)',s):
        if src==comp and dest==host and reply=='0':
            assert proc==rs and pending is None
            pending=us(t),code
        if proc==host and thr==comp and reply=='1':
            assert dest==rs and pending
            calls.append((*pending,us(t),src))
            pending=None
    lo,hi=frames[0][0],frames[-1][1]
    if pending:assert pending[0]>hi
    extra=[r for r in calls if r[0]>hi or r[2]<lo]
    if extra:print('outside composer frames',p.stem,extra)
    calls=[r for r in calls if r not in extra]
    assert len(calls)==len(commits)
    hostsp={h:schedule(s,h) for h in set(q[-1] for q in calls)}
    rows=[]
    for n,(a,b) in enumerate(frames):
        for j,(x,y) in enumerate([(x,y) for x,y in commits if a<=x<=y<=b]):
            t,code,u,h=calls[len(rows)]
            assert x<=t<=u<=y
            cpu=breakdown(hostsp[h],t,u)
            assert sum(cpu)==u-t and min(cpu)>=0
            rows.append([int(p.stem),n,j,t,u,code,h,u-t,*cpu,min((abs(v-u) for v in vb),default=-1),sum(t<=v<=u for v in irq),y-x])
    assert len(rows)==len(calls)
    wakers={us(t):src for src,t in re.findall(r'-(\d+)\s+\(.*? (\d+\.\d+): sched_wakeup: .*? pid='+rt+' ',s)}
    waits=[]
    for x,y,k in schedule(s,rt):
        if x>hi or y<lo or k!='wait' or wakers.get(y)!=comp or y<=x:continue
        overlaps=[sum(max(0,min(y,r[4])-max(x,r[3])) for r in rows if r[2]==j) for j in range(2)]
        durations=[b-a for a,b in render if a<=x<y<=b]
        waits.append([int(p.stem),x,y,y-x,*overlaps,sum(max(0,min(y,b)-max(x,a)) for a,b in frames),max(durations,default=0)])
    print(p.stem,'render',len(render),'comp',len(frames),'calls',len(rows),'irq',len(irq),'vblank',len(vb),'dmaWait',s.count('dma_fence_wait_start:'),'wakes',len(waits),'max',max((w[3] for w in waits),default=0))
    return rows,waits
def main(d):
    rows=[];waits=[]
    for p in sorted(d.glob('*.mix'),key=lambda p:int(p.stem)):
        r,w=analyze(p);rows+=r;waits+=w
    for name,data,keys in [('calls',rows,'id frame slot start end code hostTid duration run sleep ready unknown vbDistance irq commit'),('waits',waits,'id start end wait first second composition frameUs')]:
        with (d/(name+'.csv')).open('w') as f:
            writer=csv.writer(f);writer.writerow(keys.split());writer.writerows(data)
    for i in (0,1):
        v=[r for r in rows if r[0]//6==i]
        w=[r for r in waits if r[0]//6==i]
        if not v:continue
        print('group',i,Counter((r[2],r[5]) for r in v))
        for j in sorted(set(r[2] for r in v)):
            q=[r for r in v if r[2]==j]
            print('slot',j,'duration',count([r[7] for r in q]),'cpu',*[sum(r[k] for r in q) for k in range(8,12)],'irq',sum(r[13] for r in q),'nearVB',sum(0<=r[12]<=1000 for r in q))
        for cutoff in [0,5000,16000]:
            q=[r for r in w if r[3]>cutoff]
            if q:print('wake',cutoff,count([r[3] for r in q]),'overlap',*[sum(r[k] for r in q) for k in [4,5,6]],'inframe',sum(r[7]>0 for r in q))
if __name__=='__main__':main(Path(sys.argv[1]))
