"""Align low/high/low with mono trace, carrying observed frequency only."""
from collections import Counter
from pathlib import Path
import re,sys,math
def analyze(s):
    pre,s=s.split('\nTRACE\n')
    m=re.search(r'entries-in-buffer/entries-written:\s*(\d+)/(\d+)',s)
    if not m or m[1]!=m[2] or 'LOST ' in s or not s.rstrip().endswith('FINISHED'):raise ValueError('trace')
    assert 'RC=0' in pre and pre.count('quickstep')==2
    phases=[tuple(map(int,p)) for p in re.findall(r'PHASE (\d+) (\d+) (\d+) (\d+) verified',pre)]
    assert [p[0] for p in phases]==[0,1,2]
    assert all(x[2]<=y[1] for x,y in zip(phases,phases[1:]))
    clocks=[(round(float(t)*1e6),int(v)) for t,v in re.findall(r' (\d+\.\d+): gpu_frequency: state=(\d+) gpu_id=1\b',s)]
    util=[(round(float(t)*1e6),int(v)) for t,v in re.findall(r' (\d+\.\d+): clock_set_rate: gpu_util state=(\d+) ',s)]
    assert clocks and util and all(0<=v<=100 for _,v in util)
    for i,a,b,n in phases:
        assert 500000<=b-a<1000000 and n>0
        samples=[v for t,v in util if a<=t<b]
        if not samples:raise ValueError('no util')
        dwell=Counter()
        prev=-1;last=a
        for t,v in clocks:
            if t>=b:break
            if t>a:dwell[prev]+=t-last;last=t
            prev=v
        dwell[prev]+=b-last
        assert min(dwell.values())>=0 and sum(dwell.values())==b-a
        print(i,'dispatch',n*(12 if i==1 else 1),'samples',len(samples),'median',sorted(samples)[(len(samples)-1)//2],'peak',max(samples),'above92',sum(v>92 for v in samples),'shader_kHz_ms',[(k,round(v/1000,2)) for k,v in sorted(dwell.items())])
    a=phases[1][1];b=phases[2][1]
    print('changes_since_heavy_ms',[(round((t-a)/1000,2),v) for t,v in clocks if a<=t<b+150000 and v][:30])
if __name__=='__main__':
    for p in sys.argv[1:]:
        print(p);analyze(Path(p).read_text())
