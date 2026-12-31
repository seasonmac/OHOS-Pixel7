"""Time one deliberate Wi-Fi off/on cycle over USB HDC, or analyze a saved cycle."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
BIN = HERE.parents[1]/'out/wifi'


def analyze(raw, *, require_same_ap=True):
    events = {}
    for stamp, name in re.findall(r'^([0-9]+[.][0-9]+) ([a-z_]+)$', raw, re.M):
        if name in events:
            raise ValueError('duplicate event')
        events[name] = float(stamp)
    lines = raw.splitlines()
    ap_events = [v for v in lines if v in ('same_ap', 'different_ap', 'unknown_ap')]
    if len(ap_events) != 1 or (require_same_ap and ap_events != ['same_ap']):
        raise ValueError('missing or unexpected AP transition')
    for marker in ('same_gateway', 'COMPLETE', 'RC:0', 'disable=0', 'enable=0', 'active=1'):
        if lines.count(marker) != 1:
            raise ValueError('missing or repeated '+marker)
    if 'restore_failed' in lines or not re.search(r'^RC:0\nactive=1\nup\n[0-9]+\s*\Z', raw, re.M):
        raise ValueError('missing final link check')
    steps = ['associated','baseline','down','enable_request','interface_up','gateway','connected']
    if not all(k in events for k in steps+['reassociated']):
        raise ValueError('missing phase')
    if 'route' in events and not events['enable_request'] <= events['route'] <= events['connected']:
        raise ValueError('route outside sampled connection window')
    if any(events[b] < events[a] for a,b in zip(steps, steps[1:])):
        raise ValueError('inconsistent time sequence')
    origin = events['enable_request']
    lost = events.get('disconnected', events.get('radio_off'))
    if lost is None or not events['baseline'] <= lost < origin or not origin <= events['reassociated']:
        raise ValueError('missing station transition')
    probes = re.findall(r'^dns_us=(\d+) tcp_us=(\d+) error=(\d+)$', raw, re.M)
    if len(probes) < 2 or probes[0][2] != '0' or probes[-1][2] != '0':
        raise ValueError('missing TCP success')
    result = {k+'_ms': round(1000*(events[k]-origin))
              for k in ('interface_up','reassociated','gateway','connected','route') if k in events}
    result.update(dns_us=int(probes[-1][0]), tcp_us=int(probes[-1][1]),
                  over_8s=result['connected_ms'] > 8000)
    return result


def periodic(raw):
    start, = re.findall(r'^BEGIN (.+)$', raw, re.M)
    end, = re.findall(r'^END (.+)$', raw, re.M)
    def parse_time(value):
        return datetime.strptime('2000-'+value, '%Y-%m-%d %H:%M:%S')
    stamps = set()
    for stamp, outcome in re.findall(r'^(\d+-\d+ \d+:\d+:\d+)\.\d+ .*Periodic Arp Detection (success|failed)', raw, re.M):
        t = parse_time(stamp)
        if parse_time(start) <= t <= parse_time(end):
            if outcome != 'success':
                raise ValueError('periodic ARP failure')
            stamps.add(t)
    times = sorted(stamps)
    if len(times) < 3 or any(not 57 <= (b-a).total_seconds() <= 63 for a,b in zip(times,times[1:])):
        raise ValueError('need at least three consecutive periodic checks')
    samples = re.findall(r'^SAMPLE (\d+) ([0-9.]+) up (\d+)\nREPLY\ndns_us=\d+ tcp_us=(\d+) error=0$', raw, re.M)
    if ([int(x[0]) for x in samples] != list(range(1,37)) or len({x[2] for x in samples}) != 1
            or raw.count('Current State: AWAKE') != 12 or 'COMPLETE' not in raw or 'RC:0' not in raw.splitlines()):
        raise ValueError('incomplete connectivity or power observations')
    return dict(checks=len(times), samples=len(samples), max_tcp_us=max(int(x[3]) for x in samples))


def wake(raw):
    if not re.search(r'^COMPLETE\nRC:0\nactive=1\nup\n\d+\s*\Z', raw, re.M):
        raise ValueError('incomplete wake test')
    events = re.findall(r'^(\d+\.\d+) (\w+)$', raw, re.M)
    expected = ['SLEEP', 'gateway', 'connected'] + [
        'SLEEP', 'wake_request', 'wake_return', 'first_tcp', 'gateway', 'connected', 'AWAKE', 'SLEEP'] * 5
    stamps = [float(t) for t, _ in events]
    if [name for _, name in events] != expected or stamps != sorted(stamps):
        raise ValueError('invalid wake sequence')
    probes = re.findall(r'^dns_us=(\d+) tcp_us=(\d+) error=(\d+)$', raw, re.M)
    if len(probes) != 11 or any(err != '0' for _, _, err in probes):
        raise ValueError('missing TCP probe')
    rows = []
    for i, (dns, tcp, _) in enumerate(probes[1::2]):
        j = 3 + 8*i
        asleep, request, returned, first, gateway, connected = stamps[j:j+6]
        if asleep - stamps[j-1] < 7.99:
            raise ValueError('short sleep window')
        rows.append(dict(wake_return_ms=round(1000*(returned-request)),
                         first_tcp_ms=round(1000*(first-request)),
                         gateway_ms=round(1000*(gateway-request)),
                         connected_ms=round(1000*(connected-request)), dns_us=int(dns), tcp_us=int(tcp)))
    return rows


def run(target, log, screen=False, waking=False):
    hdc = ['hdc','-t',target]

    def shell(cmd, timeout=20):
        return subprocess.check_output(hdc+['shell',cmd], text=True, timeout=timeout).strip()

    devices = subprocess.check_output(['hdc','list','targets','-v'], text=True, timeout=15)
    if not any(row.split()[:3] == [target, 'USB', 'Connected'] for row in devices.splitlines()):
        raise ValueError('expected USB connection')
    if shell('param get ohos.boot.hardware') != 'panther':
        raise ValueError('expected panther')
    boot = shell('cat /proc/sys/kernel/random/boot_id')
    if not re.fullmatch('[a-f0-9-]{36}', boot):
        raise ValueError('missing boot ID')
    script = 'wake.sh' if waking else 'periodic.sh' if screen else 'reconnect.sh'
    files = [BIN/'station', BIN/'connect', BIN/'resolve', HERE/script]
    with log.open('x') as out:
        folder = shell('umask 077; mktemp -d /data/local/tmp/station.XXXXXX')
        if not re.fullmatch('/data/local/tmp/station[.][a-zA-Z0-9]{6}', folder):
            raise ValueError('unexpected directory')
        try:
            for file in files:
                digest = hashlib.sha256(file.read_bytes()).hexdigest()
                dest = folder+'/'+file.name
                subprocess.run(hdc+['file','send',str(file),dest], timeout=30, check=True)
                if not shell('sha256sum '+dest).startswith(digest+' '):
                    raise ValueError('transfer failed')
            raw = shell(f'cd {folder} && chmod 700 station resolve connect && sh {script}; '
                        'echo RC:$?; ./station state; cat /sys/class/net/wlan0/operstate '
                        '/sys/class/net/wlan0/carrier_changes', 600 if screen else 210)
            out.write(raw+'\n')
            if shell('cat /proc/sys/kernel/random/boot_id') != boot:
                raise ValueError('boot changed')
        finally:
            shell(f'cd {folder} && rm -f station connect resolve {script} && cd / && rmdir {folder}')
    return wake(raw) if waking else periodic(raw) if screen else analyze(raw)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log', type=Path)
    cli.add_argument('--cycle-usb', metavar='SERIAL', help='temporarily turn Wi-Fi off and back on')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--wake', action='store_true', help='five wakeups without Wi-Fi toggles')
    mode.add_argument('--periodic', action='store_true',
                     help='measure three screen-on ARP cycles instead of toggling Wi-Fi')
    args = cli.parse_args()
    check = wake if args.wake else periodic if args.periodic else analyze
    print(json.dumps(run(args.cycle_usb, args.log, args.periodic, args.wake) if args.cycle_usb else check(args.log.read_text())))
