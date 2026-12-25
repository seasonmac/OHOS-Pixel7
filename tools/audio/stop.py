"""Verify actual client mappings, audio progress and stop behavior in silent runs."""
from pathlib import Path
import re
import sys


def need(ok, name):
    if not ok:
        raise ValueError(name)


def check(text, guarded, pause):
    boot, = re.findall(r'^[a-f0-9-]{36}$', text, re.M)
    pid, = re.findall(r'^pid=(\d+)$', text, re.M)
    start, end = re.findall(r'^\d+ \d+$', text, re.M)
    need(start == end and '\nRELEASED\n'+end+'\n' in text, 'audio process or release')
    first, last = re.findall(r'^mapped (.+)$', text, re.M)
    path = r'/data/local/tmp/stop\.[a-zA-Z0-9]{8}' if guarded else '/system/lib64/platformsdk'
    need(first == last and re.fullmatch(path+r'/libaudio_stream_client\.z\.so', first), 'wrong client')
    rows = [tuple(map(int,row)) for row in re.findall(
        r'^callbacks=(\d+) frames=(\d+) written=(\d+) position=(\d+) timestamp=(\d+) underruns=0$', text, re.M)]
    need(len(rows) == 6 and text.count('callbacks=') == 6 and
         all(all(0 < i < j for i,j in zip(a,b)) for a,b in zip(rows,rows[1:])), 'stream progress')
    rate = (rows[-1][3]-rows[0][3])*1e9/(rows[-1][4]-rows[0][4])
    need(47000 <= rate <= 49000, 'position rate')
    mode, drops = re.findall(r'^stopped (pause|direct) drops=(\d+)$',text,re.M)[0]
    need((mode == 'pause') == pause and ('paused' in text.splitlines()) == pause, 'mode')
    lines = [line for line in text.splitlines() if 'AudioStream]' in line or 'DrainAudioStreamInner]' in line]
    need(all(line.split()[2:4] == [pid,pid] for line in lines), 'log identity')
    actions = [line.split(']',1)[1] for line in lines]
    if pause:
        need(actions.pop(0).startswith('Pause SUCCESS,'), 'pause')
        need(drops == '0', 'paused underrun')
    session = re.match(r'Stop begin for sessionId (\d+) ',actions.pop(0))
    need(session and actions.pop().startswith('Stop SUCCESS, sessionId: '+session[1]+','), 'stop')
    if pause:
        need(actions == ([] if guarded else ['Drain failed. Illegal state:5']), 'unexpected paused drain')
    else:
        need(actions == ['stopFlag:1','Drain stream SUCCESS, sessionId: '+session[1]], 'missing running drain')
    return boot, start, pid, round(rate,1), int(drops)


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    rows = []
    for i,case in enumerate(('guarded-pause','stock-pause','stock-direct','guarded-direct',
                             'guarded-direct','stock-direct','stock-pause','guarded-pause'),1):
        row = check((folder/f'{i}-{case}.log').read_text(), case.startswith('guarded'), case.endswith('pause'))
        print(i,case,*row)
        rows.append(row)
    need(len({r[:2] for r in rows}) == 1 and len({r[2] for r in rows}) == 8, 'series identity')
