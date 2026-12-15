"""Parse trace intervals, validate synchronous calls and account for overlap."""
import re
from collections import Counter

def intervals(events):
    spans=[]
    for (a,k),(b,n) in zip(events,events[1:]):
        if b<a:raise ValueError('clock order')
        state={('in','sleep'):'run',('in','preempt'):'run',
               ('preempt','in'):'ready',('sleep','wake'):'wait',
               ('wake','in'):'ready'}.get((k,n),'unknown')
        spans.append((a,b,state))
    return spans

def split(spans,a,b):
    if not spans or a<spans[0][0] or b>spans[-1][1]:return None
    total=Counter()
    for start,end,k in spans:
        if start>=b:break
        if end>a:total[k]+=min(b,end)-max(a,start)
    assert sum(total.values())==b-a
    return total

def ranges(s,tid):
    stack=[]
    result=[]
    for t,k,label in re.findall(rf'-{tid}\s+.*?(\d+\.\d+): tracing_mark_write: ([BE])\|\d+\|(?:H:)?([^|\n]*)',s):
        us=round(float(t)*1e6)
        if k=='B':stack.append((label,us))
        else:
            if not stack:raise ValueError('orphan end')
            name,start=stack.pop()
            if start>us:raise ValueError('time reversed')
            result.append((name,start,us))
    if stack:raise ValueError('unmatched begin')
    return result

def schedule(s,tid):
    ev=[]
    for sec,k,line in re.findall(r' (\d+\.\d+): sched_(switch|wakeup): (.*)',s):
        us=round(float(sec)*1e6)
        if k=='wakeup':
            if f' pid={tid} ' in line:ev.append((us,'wake'))
        elif f' next_pid={tid} ' in line:ev.append((us,'in'))
        elif f' prev_pid={tid} ' in line:ev.append((us,'preempt' if 'prev_state=R' in line else 'sleep'))
    return intervals(ev)

def breakdown(spans,a,b):
    if b<=a:raise ValueError('interval')
    v=Counter()
    if spans:
        l,r=max(a,spans[0][0]),min(b,spans[-1][1])
        if r>l:v.update(split(spans,l,r))
    v['unknown']+=b-a-sum(v.values())
    return tuple(v[k] for k in ('run','wait','ready','unknown'))

def frames(s):
    m=re.search(r'entries-in-buffer/entries-written:\s*(\d+)/(\d+)',s)
    if not m or m[1]!=m[2] or 'LOST ' in s:raise ValueError('lost trace')
    calls=[]
    pending=None
    last=0
    for t,op,nr,ret in re.findall(r'-1244\s+.*? (\d+\.\d+): sys_(enter|exit): NR (\d+)(?: = (-?\d+))?',s):
        ts=round(float(t)*1e6)
        if ts<last:raise ValueError('clock')
        last=ts
        if op=='enter':
            if pending:raise ValueError('lost exit')
            pending=(nr,ts)
        else:
            if not pending or pending[0]!=nr:raise ValueError('missing enter')
            calls.append((int(nr),pending[1],ts,int(ret)))
            pending=None
    if pending:raise ValueError('incomplete syscall')
    rows=[]
    for i,c in enumerate(calls):
        if c[0]!=68:continue
        block=calls[i:i+4]
        if [r[0] for r in block]!=[68,211,73,207] or c[3]<=0 or [r[3] for r in block[1:]]!=[60,1,1]:
            raise ValueError(('unexpected IPC',block))
        rows.append((c[1],c[3],c[2]-c[1],block[2][2]-block[2][1],block[3][2]-c[1]))
    if not rows:raise ValueError('no commands')
    return rows

def commands(s,tid):
    if not re.search(fr'-{tid}\s+.*sys_enter: NR 68\b',s):raise ValueError('missing thread')
    h=re.search(r'entries-in-buffer/entries-written: (\d+)/(\d+)',s)
    if not h or h[1]!=h[2] or 'LOST ' in s:raise ValueError('trace')
    calls=[l for l in s.splitlines() if re.search(fr'-{tid}\s+.*sys_(enter|exit): NR ',l)]
    first=next(i for i,l in enumerate(calls) if 'sys_enter: NR 68' in l)
    end=max((i+1 for i,l in enumerate(calls) if 'sys_exit: NR 207 ' in l),default=0)
    tail=calls[end:]
    if any('NR 68' in l for l in tail):
        print('excluded unfinished IPC',tid,[l.split('sys_')[-1] for l in tail])
    body=h[0]+'\n'+'\n'.join(calls[first:end])
    return frames(re.sub(fr'-{tid}(?=\s+.*sys_)','-1244',body))

def duration(a,b,segments):
    spans=sorted((max(x,a),min(y,b)) for x,y in segments if x<b and y>a)
    end=a
    total=0
    for x,y in spans:
        total+=max(0,y-max(end,x))
        end=max(end,y)
    return total
