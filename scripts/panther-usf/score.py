from pathlib import Path as P
from collections import defaultdict
import sys,math,statistics
def check(path):
 samples=defaultdict(list)
 text=P(path).read_text()
 if 'sensor_test' in text: raise SystemExit('simulated input')
 for line in text.splitlines():
  if line.startswith('sample '):
   _,kind,stamp,*values=line.split()
   row=tuple(map(float,values))
   assert len(row)==3 and all(map(math.isfinite,row))
   samples[int(kind)].append((int(stamp),row))
 assert set(samples)=={1,2,257,6},samples.keys()
 for kind,rows in sorted(samples.items()):
  assert len(rows)>10
  assert len(set(v for _,v in rows))>1
  assert all(a[0]<b[0] for a,b in zip(rows,rows[1:]))
  n=statistics.mean(math.sqrt(sum(x*x for x in xyz)) for _,xyz in rows)
  print(kind,len(rows),round(n,5))
  if kind in (257,1):assert 8.8<n<10.8
 if 'enable ' in text:assert 'OK' in text and 'rc=0' in text
 else:
  for k in samples:
   assert f'activate {k} 0' in text and f'stop {k} 0 0' in text
 print('PASS')
check(sys.argv[1])
