"""Check a panther silent output cycle. No claim about acoustic output."""
import json
from pathlib import Path
import re
import sys


def require(ok, name):
    if not ok:
        raise ValueError(name)


def check(text):
    first, last = re.findall(r'^AUDIO (\d+ \d+)\n([a-f0-9-]{36})$', text, re.M)
    require(first == last and text.rstrip().endswith('RENDER_RC 0'), 'identity or renderer')
    adapter, = re.findall(r'^([a-f0-9]{64})  /vendor/lib64/libaudio_render_adapter.z.so$', text, re.M)
    parts = text.split('PHASE ')[1:]
    require(len(parts) == 4, 'phase count')
    stamps = []
    for part, name in zip(parts, ['idle', 'early', 'late', 'stopped']):
        phase, stamp, body = part.split('\n', 2)
        require(phase == name, 'phase order')
        stamps.append(float(stamp))
        active = phase in ('early', 'late')
        expected = {'BUILDIN MIC POWER STATE':'0', 'EP1 TX Mixer INTERNAL_MIC_TX':'0',
                    'TDM_0_RX Mixer EP6':'1'}
        widgets = {'EP6 Playback':'On', 'TDM_0_RX':'On', 'INTERNAL_MIC_TX':'Off'}
        for side in ('', 'R '):
            for key, value in {'Digital PCM Volume':'625' if active else '0', 'AMP PCM Gain':'17',
                               'DSP Booted':'1', 'AMP Enable':str(int(active)), 'DSP1 Firmware':'Protection',
                               'PCM Source':'DSP', 'DSP RX2 Source':'ASPRX1'}.items():
                expected[side+key] = value
            for key in ('CSPL_ENABLE','CAL_SET_STATUS','CSPL_ERRORNO','BDLOG_OVER_TEMP_COUNT',
                        'BDLOG_OVER_EXC_COUNT','BDLOG_ABNORMAL_MUTE'):
                expected[side+'DSP1 Protection cd '+key] = '1' if key in ('CSPL_ENABLE','CAL_SET_STATUS') else '0'
            for key in ('Main AMP','SPK'):
                widgets[side+key] = 'On' if active else 'Off'
        controls = re.findall(r'^\d+ (.+?) = (\S+)$', body, re.M)
        states = re.findall(r'^([^:\n]+): (On|Off)  in ', body, re.M)
        require(sorted(controls) == sorted(expected.items()), name+' mixer or protection')
        require(sorted(states) == sorted(widgets.items()), name+' DAPM')
    require(all(a < b for a,b in zip(stamps, stamps[1:])), 'phase timestamps')
    early, late = map(int, re.findall(r'^PROGRESS (\d+)$', text, re.M))
    require(0 < early < late < 6 and '\nPROGRESS %d\nPHASE early\n'%early in text and
            '\nPROGRESS %d\nPHASE late\n'%late in text, 'stream progress')
    rows = [tuple(map(int, row)) for row in re.findall(
        r'^callbacks=(\d+) frames=(\d+) written=(\d+) position=(\d+) timestamp=(\d+) underruns=(\d+)$',
        parts[2], re.M)]
    require(len(rows) == 6 and all(not row[-1] for row in rows), 'stream samples')
    for a,b in zip(rows,rows[1:]):
        require(all(0 < x < y for x,y in zip(a[:-1],b[:-1])), 'nonmonotonic stream')
    rate = (rows[-1][3]-rows[0][3])*1e9/(rows[-1][4]-rows[0][4])
    require(47000 <= rate <= 49000, 'position rate')
    return dict(boot=first[1], services=first[0], adapter=adapter, rate_hz=round(rate,1),
                written=rows[-1][2], position=rows[-1][3])


if __name__ == '__main__':
    for path in sys.argv[1:]:
        print(path, json.dumps(check(Path(path).read_text())))
