"""Verify Inspector dispatch on non-paused, private Ark VMs."""
import json
from pathlib import Path
import re
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_profile(response, owner):
    require(response['id'] == 4 and 'error' not in response, 'stop reply')
    profile = response['result']['profile']
    require(profile['tid'] == owner, 'wrong sampled thread')
    samples = profile['samples']
    deltas = profile['timeDeltas']
    duration = profile['endTime'] - profile['startTime']
    require(750000 <= duration <= 5000000 and len(samples) == len(deltas) and
            len(samples) >= 32 and all(isinstance(t, int) and t >= 0 for t in deltas) and
            sum(deltas) == duration, 'invalid timeline')
    nodes = {node['id']:node for node in profile['nodes']}
    require(len(nodes) == len(profile['nodes']) and all(i in nodes for i in samples), 'node IDs')

    def matches(name, lo, hi):
        result = set()
        for i,node in nodes.items():
            frame = node['callFrame']
            if (frame['functionName'] == name and frame['url'].endswith('/workload.js') and
                    lo <= frame['lineNumber'] <= hi):
                result.add(i)
        return result

    children = {child for i in matches('profileSlices',6,13) for child in nodes[i]['children']}
    hot = children & matches('profileBatch',1,5)
    count = sum(i in hot for i in samples)
    require(count >= 5, 'missing workload samples')
    return duration, len(samples), count


def check_events(events, owner, sender, control):
    rows = [line.split(maxsplit=6) for line in events.splitlines()]
    require(rows and all(row[2] == owner for row in rows) and owner != sender, 'event PID')
    messages = [(row[3],json.loads(row[6].split('OnMessage: ')[1])['method'])
                for row in rows if 'WsServer OnMessage:' in row[6]]
    methods = ['enable'] if control else ['enable','setSamplingInterval','start','stop']
    require(messages == [(sender,'Profiler.'+method) for method in methods], 'socket requests')
    responders = [row[3] for row in rows if 'ProtocolHandler::SendResponse: success' in row[6]]
    require(responders == ([sender] if control else [owner]*4), 'wrong response thread')
    profiler = [(row[3],row[6].split('DFXJSNApi::')[1]) for row in rows if 'DFXJSNApi::' in row[6]]
    require(profiler == ([] if control else [(owner,'StartCpuProfilerForInfo'),
                                             (owner,'StopCpuProfilerForInfo')]), 'profiler thread')
    require(rows[-1][3] == owner and rows[-1][6] == 'StopDebug end', 'detach')


def series(root):
    require((root/'start').read_bytes() == (root/'end').read_bytes(), 'system changed')
    owners = set()
    for label in ('control','1','2','3'):
        log = (root/(label+'.log')).read_text()
        events = (root/(label+'.events')).read_text()
        require(log.endswith('detached\ndestroyed\nDONE\n') and 'registered\nconnected\n' in log, 'VM lifetime')
        if label == 'control':
            require(log.startswith('mapped /system/lib64/platformsdk/libark_tooling.so\n'), 'control mapping')
            owner, = re.findall(r'^baseline owner=(\d+) status=2 posted=0$',log,re.M)
            sender = events.splitlines()[0].split()[3]
        else:
            require(re.match(r'mapped /data/local/tmp/arkvm\.\w{8}/libark_tooling\.so\n',log), 'trial mapping')
            commands = re.findall(r'^id=(\d+) owner=(\d+) sender=(\d+) queued=0$',log,re.M)
            _,owner,sender = commands[0]
            require(commands == [(str(i),owner,sender) for i in range(1,5)] and
                    re.findall(r'^status=2 responder=(\d+) bytes=\d+$',log,re.M) == [owner]*4 and
                    'executed=1\nid=4 ' in log, 'owner task execution')
            result = check_profile(json.loads((root/(label+'.json')).read_text()),int(owner))
            print(label,owner,sender,*result)
        check_events(events,owner,sender,label=='control')
        owners.add(owner)
    require(len(owners) == 4, 'reused process')


if __name__ == '__main__':
    series(Path(sys.argv[1]))
