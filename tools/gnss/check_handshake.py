"""Check one CP2A lhd receiver-only run from handshake-device.sh."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re

PATCH = 'ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55'
STATS = re.compile(r'standby_pin=([01]) request=([01]) refs=(\d+) messages=(\d+) errors=(\d+)')
STAMP = re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\s+(\d+)\s+\d+\s+\w\s+lhd\s*:\s*(.*)$')


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def check(text):
    rows = text.splitlines()
    require(rows and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', rows[0]),
            'missing boot ID')
    require(rows[-1] == 'RESTORED' and rows.count('RESTORED') == 1 and 'BUSY' not in rows,
            'missing or ambiguous restoration')
    require([r for r in rows if r.startswith('exit=')] == ['exit=124'], 'expected 12s timeout exit=124')
    states = []
    for row in rows:
        if row.startswith('standby_pin='):
            match = STATS.fullmatch(row)
            require(match, 'malformed SPI sample')
            states.append(tuple(map(int, match.groups())))
    require(len(states) >= 3 and STATS.fullmatch(rows[1]) and STATS.fullmatch(rows[-2]), 'missing samples')
    require(states[0][:3] == states[-1][:3] == (0, 0, 0), 'receiver not idle')
    require(any(s[0] and s[2] for s in states[1:-1]), 'no active receiver')
    require(all(s[4] == states[0][4] for s in states), 'SPI error counter changed')
    require(all(a[3] <= b[3] for a, b in zip(states, states[1:])), 'SPI counter reset')
    for action in ('acquire', 'release'):
        require(f'lhd_wake {action} LHD errno=0' in rows, 'missing wake ' + action)
    require(all(r.endswith(' errno=0') for r in rows if r.startswith('lhd_wake ')), 'wake failure')
    require(not re.search(r'bOk=0|CANNOT LINK|Patch verification failed|incorrect patch|fatal signal',
                          text, re.I), 'explicit firmware or process failure')

    # Filtered console fragments overlap and need not be in timestamp order.
    events = [m.groups() for r in rows if (m := STAMP.match(r))]
    require(len({pid for _, pid, _ in events}) == 1, 'missing or mixed lhd process')
    def times(pattern):
        return sorted({datetime.strptime('2000-' + stamp, '%Y-%m-%d %H:%M:%S.%f')
                       for stamp, _, msg in events if re.search(pattern, msg)})

    def first(pattern):
        found = times(pattern)
        require(found, 'missing event ' + pattern)
        return found[0]

    start = first(r'GlLhdInterface::Init\(')
    for device in ('bbd_control', 'ttyBCM'):
        first(r'Bbd::Open\(/dev/' + device + r'\)/\d+ fd=\d+')
    opened = first(r'OpenFirmwareFile\(.*/SensorHub\.patch\) OK')
    first(r'asic_version=0x004776A0 and rom_version=408635\b')
    verified = first(r'Patch loaded and verified \(02/02 - 100%\)')
    done = first(r'OnFirmwareDownloadDone\(\) bOk=1 ulAsicVersion = 0x054776A0\b')
    ready = first(r'OnLhReady\(')
    esw = first(r'OnGnssControlCb\(ESW:READY\)')
    require(start <= opened <= verified <= done <= ready <= esw, 'invalid receiver event order')
    duration = (esw - start).total_seconds()
    require(duration < 12, 'receiver not ready before timeout')
    shutdown = times('ESW:CRASHED|ESW:NOTREADY')
    for t in shutdown:
        require(t > esw and 11 <= (t - start).total_seconds() <= 14,
                'unexpected receiver shutdown outside timeout window')
    return dict(boot=rows[0], ready_ms=round(1000 * duration), verified=True,
                spi_delta=states[-1][3] - states[0][3], timeout_exit=124,
                shutdown_notice=bool(shutdown), restored=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--patch', type=Path, help='also verify local CP2A SensorHub.patch')
    args = parser.parse_args()
    try:
        if args.patch:
            require(sha256(args.patch.read_bytes()).hexdigest() == PATCH, 'wrong SensorHub.patch digest')
        report = check(args.log.read_text())
    except (OSError, ValueError) as error:
        parser.exit(1, f'FAIL {error}\n')
    print('PASS lhd', *(f'{k}={v}' for k, v in report.items()))


if __name__ == '__main__':
    main()
