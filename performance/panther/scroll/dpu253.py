"""Deduplicate adjacent DPU ring snapshots. Require a unique counter offset."""
import csv,re,sys,statistics
from pathlib import Path
def merge(raw):
    events={};prior=set();ranges=[]
    chunks=raw.split('SAMPLE ')[1:]
    for i,s in enumerate(chunks,1):
        lines=s.strip().splitlines()
        seq,lo=map(int,lines[0].split())
        tag,seq2,hi=lines[-1].split();hi=int(hi)
        if tag!='END' or seq!=i or int(seq2)!=i or hi<lo:raise ValueError('sample')
        done=[]
        for j,line in enumerate(lines[1:-1],1):
            m=re.match(r'<\s*(\d+)\.(\d{6})>\s+(\w+)',line)
            if not m:continue
            t=int(m[1])*1000000+int(m[2]);kind=m[3]
            if kind=='DECON_FRAMEDONE':done.append(t)
            if kind=='ATOMIC_COMMIT':
                match=re.search(r'WIN: BUFFER\[(0x\w+)\] CH0 ',lines[j+1])
            else:match=re.search(r'CH0: (0x\w+),',line)
            key=t,kind
            fb=match[1] if match else ''
            if key in events and fb!=events[key]:raise ValueError('conflict')
            events[key]=fb
        if not done or (i>1 and not prior.intersection(done)):raise ValueError('disjoint')
        prior=set(done);ranges.append((done[-1],lo,hi))
    done=sorted(t for t,k in events if k=='DECON_FRAMEDONE')
    index={t:i for i,t in enumerate(done)}
    low=max(lo-index[t] for t,lo,hi in ranges)
    high=min(hi-index[t] for t,lo,hi in ranges)
    if low!=high:raise ValueError(('offset',low,high))
    return events,{t:i+low for t,i in index.items()}
def chain(events,counts):
    commits=[];starts=[];prep={};clean={};out=[]
    for (t,k),addr in sorted(events.items()):
        if k=='PREPARE_FB':prep[addr]=t
        elif k=='ATOMIC_COMMIT':commits.append((t,addr,prep.pop(addr,None)))
        elif k=='DECON_FRAMESTART':
            starts.append((t,commits[0] if len(commits)==1 else None))
            commits=[]
        elif k=='CLEANUP_FB':clean[t]=addr
        elif k=='DECON_FRAMEDONE':
            if len(starts)==1 and starts[0][1]:
                start,(at,fb,p)=starts[0]
                if fb and p and p<=at<start<t:
                    out.append((counts[t],p,at,start,t,fb))
            starts=[]
    # Cleanup may be scheduled after FRAMEDONE. Only test complete start-to-start brackets.
    for x,y,z in zip(out,out[1:],out[2:]):
        if y[0]==x[0]+1 and z[0]==y[0]+1 and x[-1]!=y[-1]:
            if x[-1] not in [v for t,v in clean.items() if y[3]<=t<z[3]]:raise ValueError(('cleanup',x,y))
    return out
if __name__=='__main__':
    for f in map(Path,sys.argv[1:]):
        events,counts=merge(f.read_text())
        rows=chain(events,counts)
        with f.with_suffix('.csv').open('w') as target:
            w=csv.writer(target);w.writerow(['count','prepare','atomic','start','done','buffer']);w.writerows(rows)
        print(f.name,len(counts),len(rows),min(counts.values()),max(counts.values()),len({x[-1] for x in rows}),statistics.median(x[4]-x[3] for x in rows))
