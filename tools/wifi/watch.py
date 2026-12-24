"""Correlate Pixel 7 wlan0 carrier, IPv4 gateway replies and system name lookups."""
import argparse
from collections import Counter
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import secrets
import subprocess
import time

PROBE = Path(__file__).resolve().parents[2]/'out/wifi/resolve'


def gateway(routes):
    candidates = set()
    for line in routes.splitlines():
        fields = line.split()
        if len(fields) < 8 or fields[0] != 'wlan0' or fields[1] != '00000000':
            continue
        if int(fields[3], 16) & 3 != 3 or fields[7] != '00000000':
            continue
        addr = ipaddress.IPv4Address(bytes.fromhex(fields[2])[::-1])
        if not (addr.is_unspecified or addr.is_multicast or addr.is_loopback):
            candidates.add(str(addr))
    if len(candidates) > 1:
        raise ValueError('multiple wlan0 gateways')
    return next(iter(candidates), None)


def parse(output):
    rows = output.splitlines()
    meta = [x.split() for x in rows if x.startswith('LINK ')]
    dns = [x.split() for x in rows if x.startswith('RESOLVE ')]
    ping = [x for x in rows if x.startswith('GW ')]
    if len(meta) != 1 or len(ping) != 1 or len(dns) != 1:
        raise ValueError('incomplete observation')
    _, uptime, state, changes, rx, tx = meta[0]
    if ping[0] not in ('GW reply', 'GW no_reply', 'GW no_route', 'GW error'):
        raise ValueError('invalid ping result')
    _, rc, v4, v6, us = dns[0]
    if rc == 'timeout':
        status = 'timeout'
    elif int(rc):
        status = 'lookup_error'
    elif int(v4) + int(v6) > 0:
        status = 'resolved'
    else:
        raise ValueError('lookup succeeded without addresses')
    return dict(uptime=float(uptime), state=state, carrier_changes=int(changes),
                rx=int(rx), tx=int(tx), gateway=ping[0].split()[1],
                resolver=status, rc=rc, elapsed_us=int(us))


def sample_command(addr, executable, host):
    # Echoing user/network data into the remote shell is forbidden.
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}', host):
        raise ValueError('invalid test hostname')
    ping = 'echo GW no_route'
    if addr:
        ping = f'''p=$(ping -I wlan0 -c 1 -W 1 {ipaddress.IPv4Address(addr)} 2>&1)
case "$p" in
  *"bytes from "*) echo GW reply ;;
  *"packets transmitted"*|*"Network is unreachable"*|*"Destination Host Unreachable"*) echo GW no_reply ;;
  *) echo GW error ;;
esac'''
    return f'''cd /sys/class/net/wlan0 || exit 2
read up rest </proc/uptime
echo LINK "$up" $(cat operstate carrier_changes statistics/rx_bytes statistics/tx_bytes)
{executable} {host} &
probe=$!
{ping}
wait "$probe"
rc=$?
case "$rc" in 0) ;; 142) echo RESOLVE timeout 0 0 8000000 ;; *) exit 3 ;; esac'''


def run(args):
    hdc = ['hdc', '-t', args.serial]

    def shell(cmd):
        marker = 'DONE_' + secrets.token_hex(8)
        s = subprocess.check_output(hdc + ['shell', cmd+'\necho '+marker+'_$?'],
                                    text=True, timeout=22).strip()
        if not s.endswith(marker+'_0'):
            raise RuntimeError('HDC or device command failed')
        return s.rsplit(marker, 1)[0].strip()

    if shell('param get ohos.boot.hardware') != 'panther':
        raise ValueError('expected panther')
    boot = shell('cat /proc/sys/kernel/random/boot_id')
    if not re.fullmatch('[0-9a-f-]{36}', boot):
        raise ValueError('missing boot ID')
    digest = hashlib.sha256(PROBE.read_bytes()).hexdigest()
    folder = shell('umask 077; mktemp -d /data/local/tmp/wifi.XXXXXX')
    if not re.fullmatch('/data/local/tmp/wifi[.][a-zA-Z0-9]+', folder):
        raise ValueError('invalid temporary path')
    exe = folder+'/resolve'
    results = Counter()
    try:
        subprocess.run(hdc+['file', 'send', str(PROBE), exe], timeout=30, check=True)
        if shell('sha256sum '+exe).split()[0] != digest:
            raise ValueError('wrong helper checksum')
        shell('chmod 700 '+exe)
        with args.out.open('x') as out:
            previous = None
            for index in range(args.count):
                start = time.monotonic()
                if shell('cat /proc/sys/kernel/random/boot_id') != boot:
                    raise RuntimeError('boot changed')
                addr = gateway(shell('cat /proc/net/route'))
                if not addr:
                    route = shell(exe+' --wlan-gateway')
                    if route != 'NONE':
                        ip = ipaddress.IPv4Address(route)
                        if ip.is_multicast or ip.is_unspecified or ip.is_loopback:
                            raise ValueError('invalid wlan0 gateway')
                        addr = str(ip)
                row = parse(shell(sample_command(addr, exe, args.host)))
                row.update(seq=index, boot=boot, gateway_changed=index > 0 and previous != addr)
                previous = addr
                results[row['gateway'], row['resolver']] += 1
                print(json.dumps(row), file=out, flush=True)
                if row['gateway'] == 'error':
                    raise RuntimeError('unsupported ping invocation or permission error')
                if index+1 < args.count:
                    time.sleep(max(0, 2 - (time.monotonic()-start)))
            if shell('cat /proc/sys/kernel/random/boot_id') != boot:
                raise RuntimeError('boot changed')
        print('observations', results)
    finally:
        if shell('cat /proc/sys/kernel/random/boot_id') == boot:
            shell(f'if test -f {exe}; then unlink {exe}; fi; rmdir {folder}')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('serial')
    p.add_argument('host')
    p.add_argument('out', type=Path)
    p.add_argument('--count', type=int, default=180)
    args = p.parse_args()
    if args.count < 1 or args.out.exists():
        p.error('choose a positive sample count and a new output file')
    sample_command(None, 'resolve', args.host)
    run(args)
