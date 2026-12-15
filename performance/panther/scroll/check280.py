"""Require matched app relaunches, cover hashes, permissions and complete measurement windows."""
from pathlib import Path
import csv,hashlib,re,sys
from collections import defaultdict
from statistics import median
from ast import literal_eval
from direct268 import measure,show
from bound268 import bounds
def check(first,second):
    pids=set();fingerprints=set()
    for j in range(6):
        d=first if j<2 else second
        log=(d.parent/(d.name+'.log')).read_text()
        if j%2==0:fingerprints=set()
        images=(d/f'covers{j}').read_text()
        keys=sorted(re.findall(r'^IMAGE (\d+x\d+) ([0-9a-f]{64})$',images,re.M))
        assert len(set(v for _,v in keys))==12 and len(keys)==12
        pid=re.search(r'^PID (\d+)$',images,re.M)[1]
        assert f'app {j} {pid}\n' in log and pid not in pids
        pids.add(pid)
        dirs=int(re.search(r'^DIRECTORY (\d+)$',images,re.M)[1])
        assert f'EVENTS {dirs+12}\n' in images and re.findall(r'^ *(\d+) (\w+)$',images,re.M)==[(str(dirs+12),'r')]
        assert 'recommend code=200' in images and '12 stringForTime hours' in images
        fingerprints.add(hashlib.sha256(repr(keys).encode()).hexdigest())
        if j%2:
            assert len(fingerprints)==1
            print('matched pair',j//2,*fingerprints,len(pids))
    records=[]
    for d in [first,second]:
        with (d/'scores.csv').open() as f:
            records.extend({k:int(v) if k!='mode' else v for k,v in r.items()} for r in csv.DictReader(f))
    assert [r['id'] for r in records]==list(range(12))
    groups=defaultdict(list)
    for r in records:
        i=r['id']
        d=first if i<4 else second
        assert r['mode']==('split' if '011001'[i//2]=='1' else 'default')
        with (d/f'{i}.bound.csv').open() as f:rows=list(csv.DictReader(f))
        hashes=[literal_eval(j['hashes']) if j['hashes'] else None for j in rows]
        irq=[int(j['irq_us']) for j in rows]
        m=measure(irq,hashes)
        assert m['panel']==r['gaps'] and m['duration']==r['duration']
        assert max(v-u for u,v in zip(irq,irq[1:]))==r['peak']
        assert m['changes']>0
        show(str(i),[m])
        r['metrics']=m
        r['upper']=bounds(hashes)[1]
        r['changes']=m['changes']
        r['unknown']=m['unknown']
        for suffix in ['',('Back' if i%2 else 'First')]:
            groups[r['mode']+suffix].append(r)
    for label,v in groups.items():
        assert len(v)==(6 if label in ('split','default') else 3)
        show(label,[r['metrics'] for r in v])
        def total(k):return sum(r[k] for r in v)
        def peak(k):return max(r[k] for r in v)
        print(label,'gestures',len(v),'change/s upper/s',*[round(total(k)*1e6/total('duration'),3) for k in ('changes','upper')],'unknown',total('unknown'),'peakUs',peak('peak'),'readyUs',total('ready'),'maxReady',peak('longestReady'),'targetBigUs',total('targetBig'),'sameRenderUs',total('sameRender'),'sameWorkerUs',total('sameWorker'),'bytes',total('bytes'),'large',total('big'),'maxBytes',peak('maxBytes'),'slow',total('slow'),'maxRender',peak('maxRender'))
if __name__=='__main__':check(*map(Path,sys.argv[1:]))
