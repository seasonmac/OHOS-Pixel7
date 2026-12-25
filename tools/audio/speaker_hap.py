"""Check silent ArkTS stream controls and report stop-time underflow separately."""
from pathlib import Path
import re
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check(text, pause):
    boot, = re.findall(r'^[0-9a-f-]{36}$', text, re.M)
    pid, = re.findall(r'^PID (\d+)$', text, re.M)
    start, end = re.findall(r'^\d+ \d+$', text, re.M)
    require(start == end and text.rstrip().endswith('\n'+pid), 'service or app changed')
    for prefix in ('', 'R '):
        states = re.findall('^'+prefix+r'SPK: (On|Off) ', text, re.M)
        require(len(states) == 14 and states.count('On') >= 4 and states[-2:] == ['Off']*2, 'speaker path')
    events = re.findall(rf'^\S+ (\d+:\d+:\d+\.\d+) +{pid} +{pid} I A01200/DevSpeaker: (.+)$', text, re.M)
    before, outputs, *reports, released = events
    level = int(before[1].removeprefix('before='))
    require(before[1] == f'before={level}' and level >= 0 and outputs[1]=='outputs=1 type=2' and
            released[1]==f'released media={level}' and 'DevSpeaker: error=' not in text, 'output or volume')
    stages = [('low',2,'0.25'),('mute',2,'0'),('pause',5,'0'),('held',5,'0'),
              ('resume',2,'0'),('half',2,'0.5')]
    if pause:
        stages.append(('quiesce',5,'0.5'))
    stages.append(('stop',3,'0.5'))
    require(len(stages) == len(reports), 'stage count')
    previous = 0
    times = {}
    for (name,state,volume), (stamp,report) in zip(stages,reports):
        match = re.fullmatch(rf'{name} state={state} frames=(\d+) volume=(\S+) media={level} drops=(\d+)',report)
        require(match and match[2]==volume, name+' controls')
        frames, drops = int(match[1]), int(match[3])
        require(frames >= previous and (state != 2 or frames > previous), name+' progress')
        require(name != 'held' or frames == previous, 'pause leaked frames')
        require(name == 'stop' or not drops, name+' underflow')
        previous = frames
        h,m,s = stamp.split(':')
        times[name] = int(h)*3600+int(m)*60+float(s)
    require(1 <= (times['held']-times['pause'])%86400 < 3, 'pause duration')
    begin, = re.findall(r'\[StopAudioStream\]Stop begin for sessionId (\d+) ', text)
    tail = text.split('[StopAudioStream]Stop begin')[1]
    finish = f'[StopAudioStream]Stop SUCCESS, sessionId: {begin},'
    require(tail.index(finish) < tail.index('DevSpeaker: stop state='), 'stop confirmation')
    draining = tail.split(finish)[0]
    success = f'[DrainAudioStreamInner]Drain stream SUCCESS, sessionId: {begin}'
    if pause:
        require('Drain stream SUCCESS' not in draining and 'stopFlag:1' not in draining, 'unexpected drain')
        drain = 'skipped' if '[DrainAudioStreamInner]' not in draining else 'rejected'
        if drain == 'rejected':
            require('[DrainAudioStreamInner]Drain failed. Illegal state:5' in draining, 'unknown drain error')
    else:
        require(draining.index('[DrainAudioStreamInner]stopFlag:1') < draining.index(success), 'drain sequence')
        drain = 'completed'
    return dict(drain=drain, boot=boot, services=start, pid=pid, media=level, frames=frames, stop_drops=drops,
                stop_path_ms=round(1000*((times['stop']-times['half'])%86400)))


def series(root):
    rows = [check((root/(name+'.log')).read_text(), name.endswith('pause'))
            for name in ('1-direct','2-pause','3-pause','4-direct','5-pause','6-direct','7-direct','8-pause')]
    require(len({(r['boot'], r['services'], r['media']) for r in rows}) == 1 and
            len({r['pid'] for r in rows}) == 8, 'series identity')
    require('uninstall bundle successfully' in (root/'remove.log').read_text(), 'cleanup')
    return rows


if __name__ == '__main__':
    for result in series(Path(sys.argv[1])):
        print(result)
