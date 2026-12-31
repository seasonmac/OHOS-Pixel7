"""Check complete main-screen fence handoffs, not just queue submission."""
from pathlib import Path
import re
import sys
from verify import validate


def trace_check(text):
    count = validate(text)
    transfers = re.findall(r'PantherVK handoff fd=(-?\d+) rc=(-?\d+)', text)
    if len(transfers)!=count or any(int(fd)<0 or int(rc) for fd,rc in transfers):
        raise ValueError('incomplete display handoff')
    return count


def screen_check(text):
    rows = [dict(re.findall(r'(\w+)=(\d+)',line)) for line in text.splitlines()
            if line.startswith('Panther RSUniRender screen')]
    if not rows:
        raise ValueError('no counters')
    previous = 0
    for row in rows:
        if not all(row.get(k)=='0' for k in ('syncSubmit','presentFailed','fallback','lost')):
            raise ValueError('sync fallback or failed presentation')
        count=int(row.get('frames','0'))
        if count<=0 or count<previous or any(row.get(k)!=str(count) for k in ('submitted','fenced')):
            raise ValueError('counter mismatch')
        previous=count
    return previous


def display_check(text):
    def pair(key):
        values=re.findall(r'^'+key+r' (\d+)$',text,re.M)
        if len(values)!=2:
            raise ValueError('missing display statistics')
        return list(map(int,values))
    for name in ['underrun_cnt','ecc_cnt','idma_err_cnt']:
        if pair(name)!=[0,0]:
            raise ValueError(name)
    a,b=pair('frame_done_count')
    pids=re.findall(r'^rs=(\d+) ',text,re.M)
    if len(pids)!=2 or pids[0]!=pids[1] or b<=a:
        raise ValueError('display stalled or RS restarted')
    return b-a


if __name__=='__main__':
    folder=Path(sys.argv[1])
    print('screen',screen_check('\n'.join((folder/name).read_text() for name in
          ['launch','cardcheck','check','end','final','after.stats'])))
    print('display',display_check((folder/'after.stats').read_text()))
    for name in sys.argv[2:]:
        print(name, trace_check(Path(name).read_text(errors='replace')))
