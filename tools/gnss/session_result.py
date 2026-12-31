"""Check isolation and callbacks separately from acquisition of a real fix."""
import argparse
import re
from pathlib import Path


def receiver_summary(log):
    rows = []
    for line in log.splitlines():
        if line.startswith('receiver='):
            row = re.fullmatch(r'receiver=(before|client|active|after) pin=([01]) refs=(\d+) '
                               r'irq=(-?\d+) pps=(-?\d+) messages=(\d+) errors=(\d+)', line)
            if not row:
                raise ValueError('bad receiver snapshot')
            rows.append((row[1], *map(int, row.groups()[1:])))
    if len(rows) < 3 or [r[0] for r in rows] != ['before', 'client'] + ['active']*(len(rows)-3) + ['after']:
        raise ValueError('missing receiver snapshot')
    if any(r[6] != rows[0][6] for r in rows):
        raise ValueError('SPI errors changed')
    def delta(index):
        values = [row[index] for row in rows[1:]]
        if min(values) < 0 or values != sorted(values):
            return 'unavailable'
        return str(values[-1] - values[0])
    lines = log.splitlines()
    verified = all(mark in lines for mark in ('rx_patch_verified', 'rx_download_done', 'rx_ready'))
    return (f'receiver_firmware={"verified" if verified else "unconfirmed"} '
            f'active_samples={sum(1 for r in rows if r[0] == "active" and r[1] and r[2])} '
            f'irq_delta={delta(3)} pps_delta={delta(4)} spi_delta={delta(5)}')


def inspect(log, adapter=None):
    lines = log.splitlines()
    actual = 'GNSS_ADAPTER=1' in lines
    if adapter is not None and adapter != actual:
        raise ValueError('wrong client mode')
    if len(lines) < 6 or lines[-1] != 'RESTORED' or 'BUSY' in lines:
        raise ValueError('incomplete session')
    if not all(line.startswith('standby_pin=0 request=0 refs=0 ') for line in (lines[1], lines[-2])):
        raise ValueError('receiver not idle')
    for name in ('gpsd', 'lhd'):
        prefix = f'daemon_exit_{name}='
        exits = [line[len(prefix):] for line in lines if line.startswith(prefix)]
        if exits == ['0'] and name == 'gpsd' and 'after_cleanup=gpsd' in lines:
            if lines.index('after_cleanup=gpsd') <= lines.index('stop=0'):
                raise ValueError('premature gpsd shutdown')
        elif exits != ['124']:
            raise ValueError(name+' did not survive until shutdown')
    if any(item in log for item in ('OnChipReset', 'Fatal signal', 'CANNOT LINK', 'sensor_abi_failed',
                                    'sensor_queue_abi_failed')):
        raise ValueError('runtime failure')
    if 'GNSS_DIAG=1' in lines:
        receiver_summary(log)
        if any(mark in lines for mark in ('rx_patch_parse_error', 'rx_download_error', 'rx_radio_config_error')):
            raise ValueError('receiver firmware or radio error')
    markers = ['ISOLATED']
    if actual:
        markers += ['GNSS_ADAPTER=1', 'adapter_loader=system table_size=96']
        if sum(line.startswith('adapter_loader=') for line in lines) != 1:
            raise ValueError('ambiguous adapter loader')
    elif any(line.startswith('adapter_loader=') for line in lines):
        raise ValueError('unexpected adapter')
    markers += ['init=0', 'mode=0', 'start=0', 'stop=0', 'STOPPED', 'RESTORED']
    pos = 0
    for marker in markers:
        if lines.count(marker) != 1:
            raise ValueError('missing or repeated '+marker)
        pos = lines.index(marker, pos)+1
    if actual or any(x.startswith('session_seconds=') for x in lines):
        required = ['after_cleanup=gpsd', 'after_cleanup=lhd']
        if not actual:
            required += ['sv_on_rc=0', 'sv_off_rc=0']
        for item in required:
            if lines.count(item) != 1:
                raise ValueError('missing '+item)
    summaries = [s for s in lines if s.startswith('cleanup=')]
    if len(summaries) != 1 or not summaries[0].startswith('cleanup=1 '):
        raise ValueError('missing unique callback summary')
    if not lines.index('stop=0') < lines.index(summaries[0]) < lines.index('STOPPED'):
        raise ValueError('bad shutdown order')
    data = dict(re.findall(r'(\w+)=(-?\d+)', summaries[0]))
    if actual:
        # The worker only acknowledges STOPPED after successful unsubscribe,
        # stop and cleanup with zero ABI errors. User callbacks come via OHOS.
        events = [(i, re.fullmatch(r'gps_status=([1-4]) since_init_ms=(\d+)', line))
                  for i, line in enumerate(lines) if line.startswith('gps_status=')]
        if (len(events) != 4 or data.get('status') != '4' or
                not all(match and match[1] == code for (_, match), code in zip(events, '3124'))):
            raise ValueError('incomplete adapter status transitions')
        times = [int(match[2]) for _, match in events]
        if (not lines.index('mode=0') < events[0][0] < events[-1][0] < lines.index('stop=0') or
                times != sorted(times) or times[-1] > int(data.get('elapsed_ms', -1))):
            raise ValueError('adapter event outside lifecycle')
        peak = int(data.get('peak_sv', -1))
        if int(data.get('sv_reports', -1)) < 1 or not 0 <= peak <= 64:
            raise ValueError('missing adapter satellite reports')
        fixed = int(data.get('location_reports', -1))
        if fixed < 0 or data.get('valid') != str(int(fixed > 0)):
            raise ValueError('inconsistent adapter fix summary')
        expected = 0 if fixed else 18 if peak else 19
        if [s for s in lines if s.startswith('client_exit=')] != [f'client_exit={expected}']:
            raise ValueError('adapter client failure')
    elif data.get('abi_errors') != '0' or data.get('outside_session') != '0':
        raise ValueError('invalid callbacks')
    return data


def result(log, adapter=None):
    data = inspect(log, adapter)
    if data.get('valid') != '1' or log.splitlines().count('client_exit=0') != 1:
        raise ValueError('no valid location')
    if int(data.get('location_reports', 0)) < 1 or not 0 <= int(data.get('first_fix_ms', -1)) <= int(data.get('elapsed_ms', -1)):
        raise ValueError('invalid first fix time')
    return 'valid=1 first_fix_ms=' + data['first_fix_ms']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--adapter', type=int, choices=(0, 1))
    args = parser.parse_args()
    text = args.log.read_text()
    try:
        if 'GNSS_DIAG=1' in text.splitlines():
            print(receiver_summary(text), flush=True)
        if 'GNSS_ADAPTER=1' in text.splitlines():
            data = inspect(text, args.adapter)
            print('adapter_callbacks=verified sv_reports=' + data['sv_reports'] + ' peak_sv=' + data['peak_sv'],
                  flush=True)
        print(result(text, args.adapter))
    except ValueError as e:
        parser.exit(1, f'GNSS verification failed: {e}\n')
