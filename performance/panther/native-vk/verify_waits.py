"""Match composer_host waits to the tested RenderService Mali sync timeline."""
import re
import sys
from pathlib import Path
from statistics import median

EVENT = re.compile(
    r'\(\s*(\d+)\)\s+\[\d+\].*? (\d+\.\d+): dma_fence_(signaled|wait_start|wait_end): '
    r'driver=mali timeline=(\d+-(\d+)_\S+) context=(\d+) seqno=(\d+)')

def match(trace, renderer, composer):
    signals, starts, ends = {}, {}, {}
    for pid, stamp, event, timeline, owner, ctx, seq in EVENT.findall(trace):
        if owner!=str(renderer) or (event!='signaled' and pid!=str(composer)):
            continue
        dest = dict(signaled=signals,wait_start=starts,wait_end=ends)[event]
        key=(timeline,ctx,seq)
        if key in dest:
            raise ValueError('repeated event '+event)
        dest[key]=float(stamp)
    if not starts or starts.keys()!=ends.keys():
        raise ValueError('incomplete composer waits')
    if any(k not in signals or ends[k]<max(signals[k],starts[k]) for k in starts):
        raise ValueError('missing or late GPU completion')
    elapsed=[(ends[k]-v)*1000 for k,v in starts.items()]
    return len(elapsed),sum(signals[k]>v for k,v in starts.items()),median(elapsed),max(elapsed)

if __name__=='__main__':
    print('matched, pending at start, median ms, max ms')
    print(match(Path(sys.argv[1]).read_text(errors='replace'),sys.argv[2],sys.argv[3]))
