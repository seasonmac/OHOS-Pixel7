"""Compare panther DSI events against the factory CP3A.261005.002.A1 P10 module."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys

P10 = 'bb2b31ed5007574af325392bfc9f4f92212d60bd84321f698897bf23d9248aae'
LATEST = 1 << 31


def check(ok, why):
    if not ok:
        raise ValueError(why)


def factory(module):
    # The pinned arm64 module uses 32-byte exynos_dsi_cmd and RELA pointers.
    blob = module.read_bytes()
    check(sha256(blob).hexdigest() == P10, 'unexpected P10 Android module')
    tool = Path(os.environ.get('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native'))/'llvm/bin/llvm-readelf'
    dump = subprocess.check_output([tool, '-SW', '-sW', '-rW', module], text=True)
    section, = re.findall(r'\] \.rodata +PROGBITS +\w+ +(\w+)', dump)
    base = int(section, 16)
    rela = dump.split("Relocation section '.rela.rodata'")[1].split('\n\n')[0]
    offsets = {int(a,16):int(b,16) for a,b in re.findall(
        r'^(\w+) +\w+ +R_AARCH64_ABS64 +\w+ +\.rodata \+ (\w+)', rela, re.M)}
    tables = {}
    for key in ('init', 'mode_ns_60', 'mode_hs_90'):
        addr, size = re.findall(r'\d+: (\w+) +(\d+) OBJECT .* s6e3fc3_p10_'+key+'_cmds$', dump, re.M)[0]
        rows = []
        for i in range(int(addr,16), int(addr,16)+int(size), 32):
            length, delay, mask = struct.unpack_from('<Q8xII', blob, base+i)
            if mask & LATEST:
                start = base+offsets[i+8]
                rows.append((blob[start:start+length].hex(' '),delay))
        check(rows, 'empty command table')
        tables[key] = rows
    return tables


def events(log):
    (kept, total), = re.findall(r'^# entries-in-buffer/entries-written: (\d+)/(\d+)', log, re.M)
    lines = re.findall(r'(\d+)\.(\d{6}): ((?:dsi_tx|dsi_cmd_fifo_status|irq_handler_entry|tracing_mark_write): .*)', log)
    check(kept == total == str(len(lines)), 'trace loss')
    check(log.count('TRACE_CLOSED') == 1 and re.findall('^ERRORS .*$',log,re.M) == ['ERRORS 0 0']*2, 'cleanup or panel errors')
    tx, te = [], []
    for sec, us, line in lines:
        t = int(sec)*1000000 + int(us)
        if line.startswith('dsi_tx:'):
            tx.append((t,line.split('tx=[')[1].split(']')[0]))
        if line.endswith('name=exynos-crtc-0'):
            te.append(t)
    return tx, te


def cadence(times):
    gaps = [b-a for a,b in zip(times,times[1:])]
    check(len(gaps) >= 50 and min(gaps)>0, 'short or invalid TE series')
    rate = 1e6*len(gaps)/(times[-1]-times[0])
    return dict(n=len(gaps), median_us=median(gaps), min_us=min(gaps), max_us=max(gaps),
                hz=round(rate,2), high_refresh=88 <= rate <= 92 and 10800 <= median(gaps) <= 11400)


def motion(log):
    from tools.graphics.launcher import intervals, summary
    rounds = re.findall(r'^MOTION ([0-9.]+) (\d+)\n(.*?)^MOTION_END$',log,re.M|re.S)
    check([x for _,x,_ in rounds] == ['850','200']*2 and 'POST 90 90 0 0 0' in log, 'motion or DPU errors')
    result = {}
    for event in ('TE_INTERRUPT', 'DECON_FRAMEDONE'):
        gaps = []
        for stamp, _, body in rounds:
            check(body.count('No Error') == 1, 'gesture failed')
            times = [int(a)*1000000+int(b) for a,b in re.findall(
                r'^EDGE (\d+)\.(\d{6}) '+event+'$',body,re.M)]
            gaps.extend(intervals(times,round(float(stamp)*1e6)))
        cycle = median(gaps)
        result[event] = dict(median_us=cycle, **summary(gaps, cycle))
    return result


def compare(wake, switch, tables):
    check('\n2147483648\n' in wake and '\nOn\n90\n90\n' in wake, 'revision or wake mode')
    check('RESTORED 90 90 Off' in switch and 'SuspendDevice is called' in wake, 'not restored')
    check(len(re.findall(r'^mode=(?:60|90) rc=0$',switch,re.M)) == 2, 'mode request failed')
    first,last = re.findall(r'^[a-f0-9-]{36}$', switch, re.M)
    check(first == last, 'reboot during switch')
    init, te = events(wake)
    commands = [v for _,v in init]
    table = tables['init']
    check(commands[:len(table)] == [cmd for cmd,_ in table], 'factory initialization mismatch')
    for i,(_,delay) in enumerate(table):
        check(init[i+1][0]-init[i][0] >= delay*1000, 'missing delay')
    def freq(v):
        return ['f0 5a 5a', '60 '+v, 'f7 0f', 'f0 a5 a5']
    check(commands[len(table):len(table)+4] == freq('08') and commands[-1] == '29', 'wake frequency')
    tx, edges = events(switch)
    ns, hs = [[v for v,_ in tables[k]] for k in ('mode_ns_60','mode_hs_90')]
    check([v for _,v in tx] == freq('00')+ns+freq('08')+hs, 'factory mode sequence mismatch')
    result = dict(init=len(table), sleep_out_us=init[1][0]-init[0][0],
                wake=cadence([t for t in te if t>init[-1][0]]),
                ns60=len(ns), hs90=len(hs), hs90_duration_us=tx[-1][0]-tx[-len(hs)][0],
                ns=cadence([t for t in edges if tx[3+len(ns)][0]<t<tx[4+len(ns)][0]]),
                hs=cadence([t for t in edges if t>tx[-1][0]]))


    if 'MOTION ' in switch or 'POST ' in switch:
        result['motion'] = motion(switch)
    return result


if __name__ == '__main__':
    module, wake, switch = map(Path,sys.argv[1:])
    result = compare(wake.read_text(),switch.read_text(),factory(module))
    print(json.dumps(result,indent=2))
