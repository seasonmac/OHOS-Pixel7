"""Distinguish restoring the test device from a successful GNSS fix."""
import re
import sys
from pathlib import Path


def result(log):
    lines = log.splitlines()
    if len(lines) < 6 or lines[-1] != 'RESTORED' or 'STOPPED' not in lines or 'ISOLATED' not in lines:
        raise ValueError('incomplete session')
    if not all(line.startswith('standby_pin=0 request=0 refs=0 ') for line in (lines[1], lines[-2])):
        raise ValueError('receiver not idle')
    for name in ('gpsd', 'lhd'):
        if lines.count(f'daemon_exit_{name}=124') != 1:
            raise ValueError(name+' did not survive until shutdown')
    if any(item in log for item in ('Fatal signal', 'CANNOT LINK', 'sensor_abi_failed', 'sensor_queue_abi_failed')):
        raise ValueError('runtime failure')
    pos = 0
    for marker in ('ISOLATED', 'init=0', 'mode=0', 'start=0', 'stop=0'):
        pos = lines.index(marker, pos)+1
    summaries = [s for s in lines[pos:] if s.startswith('cleanup=1 ')]
    if len(summaries) != 1:
        raise ValueError('missing unique callback summary')
    data = dict(re.findall(r'(\w+)=(-?\d+)', summaries[0]))
    if data.get('abi_errors') != '0' or data.get('outside_session') != '0':
        raise ValueError('invalid callbacks')
    if data.get('valid') != '1' or lines.count('client_exit=0') != 1:
        raise ValueError('no valid location')
    if int(data.get('location_reports', 0)) < 1 or not 0 <= int(data.get('first_fix_ms', -1)) <= int(data.get('elapsed_ms', -1)):
        raise ValueError('invalid first fix time')
    return 'valid=1 first_fix_ms=' + data['first_fix_ms']


if __name__ == '__main__':
    try:
        print(result(Path(sys.argv[1]).read_text()))
    except ValueError as e:
        sys.exit(f'GNSS verification failed: {e}')
