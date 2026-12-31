"""Validate a DevProbe Ark profile against its app PID and source tree."""
import json
from pathlib import Path
import sys


def need(test, reason):
    if not test:
        raise ValueError(reason)


def check(profile, pid):
    need(profile['tid'] == pid and pid > 0, 'not the current main thread')
    samples, deltas = profile['samples'], profile['timeDeltas']
    duration = profile['endTime'] - profile['startTime']
    need(len(samples) == len(deltas) and len(samples) >= 32 and duration > 0,
         'incomplete sample stream')
    need(all(isinstance(t, int) and t >= 0 for t in deltas) and sum(deltas) == duration,
         'invalid timing')
    nodes = {node['id']: node for node in profile['nodes']}
    need(len(nodes) == len(profile['nodes']) and all(i in nodes for i in samples),
         'invalid node reference')
    source = 'entry/src/main/ets/pages/Index.ets'
    lines = (Path(__file__).parent/'app'/source).read_text().splitlines()
    def frames(name):
        start = next(i for i,s in enumerate(lines, 1) if 'function '+name+'(' in s)
        end = lines.index('}', start) + 1
        found = set()
        for i,node in nodes.items():
            f = node['callFrame']
            if (f['functionName'] == name and f['url'] == source and
                    start <= f['lineNumber'] <= end):
                found.add(i)
        return found

    # Ark hitCount can differ from the emitted timeline. Count recorded events.
    children = {child for i in frames('profileSlices') for child in nodes[i]['children']}
    hot = frames('profileBatch') & children
    count = sum(i in hot for i in samples)
    need(count >= 5, 'missing sampled profileSlices -> profileBatch stack')
    return {'tid':pid, 'duration_us':duration, 'samples':len(samples),
            'batch_samples':count, 'source':source,
            'lines':sorted({nodes[i]['callFrame']['lineNumber'] for i in hot})}


if __name__ == '__main__':
    print(json.dumps(check(json.loads(Path(sys.argv[1]).read_text()), int(sys.argv[2]))))
