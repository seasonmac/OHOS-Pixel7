"""Require matching client and kernel-reported Binder sender on all calls."""
from pathlib import Path
import re
import sys


def validate(log):
    lines = log.splitlines()

    def single(pattern):
        matches = [m for line in lines if (m := re.fullmatch(pattern, line))]
        if len(matches) != 1:
            raise ValueError(f'expected exactly one {pattern}')
        return int(matches[0][1])

    server = single(r'fp_server_pid=(\d+) uid=1115')
    client = single(r'fp_client_pid=(\d+) uid=1000 version_rc=0 version=2\.0')
    if server == client or min(server, client) <= 1:
        raise ValueError('distinct server and client processes required')
    required = [
        'fp_private_binder=1', 'fp_remote_list_rc=0 count=1', 'fp_remote_property_rc=0',
        'fp_remote_property_ack=1', 'executor_deaths=1', 'fp_host_exit=0 fp_client_exit=0',
        'fp_binder_restored=1', 'FP_BINDER_PAIR_OK',
        *(f'fp_driver_call={code} sender_uid=1000 sender_pid={client}' for code in (0, 1)),
        *(f'fp_{op}_uid=1000 fp_{op}_pid={client}' for op in ('list', 'property')),
    ]
    for marker in required:
        if lines.count(marker) != 1:
            raise ValueError(f'missing or repeated {marker}')
    for prefix, count in [('fp_server_pid=', 1), ('fp_client_pid=', 1), ('fp_driver_call=', 2),
                          ('fp_list_uid=', 1), ('fp_property_uid=', 1), ('executor_deaths=', 1)]:
        if sum(line.startswith(prefix) for line in lines) != count:
            raise ValueError(f'unexpected extra telemetry {prefix}')
    properties = [line for line in lines if line.startswith('sensorInfo=')]
    if len(properties) != 2 or properties[0] != properties[1]:
        raise ValueError('remote property differs from direct result')
    if not (lines.index('fp_remote_property_ack=1') < lines.index('driver_released=1')
            < lines.index('executor_deaths=1')):
        raise ValueError('premature executor death')


if __name__ == '__main__':
    validate(Path(sys.argv[1]).read_text())
