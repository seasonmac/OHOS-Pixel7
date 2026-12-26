"""Require matching client and kernel-reported Binder sender on all calls."""
from pathlib import Path
import re
import sys


def validate(log, *, legacy=False):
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
        f'fp_driver_call=0 sender_uid=1000 sender_pid={client}',
    ]
    rounds = 1 if legacy else 2
    repeated = {f'fp_driver_call=1 sender_uid=1000 sender_pid={client}',
                *(f'fp_{op}_uid=1000 fp_{op}_pid={client}' for op in ('list', 'property'))}
    required.extend(repeated)
    if not legacy:
        required.extend([f'fp_info_uid=1000 fp_info_pid={client}', 'fp_executor_info=unsupported',
                         'fp_repeat_endpoint=1 fp_repeat_property=1',
                         'list_rc=0 stage=3', 'list_rc=0 stage=4', 'property_rc=0 stage=4'])
        repeated.add('property_rc=0 stage=4')
        if single(r'fp_remote_info_rc=(-?\d+)') == 0:
            raise ValueError('read-only endpoint reported an executor identity')
    for marker in required:
        if lines.count(marker) != (rounds if marker in repeated else 1):
            raise ValueError(f'unexpected occurrence count for {marker}')
    for prefix, count in [('fp_server_pid=', 1), ('fp_client_pid=', 1), ('fp_driver_call=', rounds+1),
                          ('fp_list_uid=', rounds), ('fp_property_uid=', rounds), ('executor_deaths=', 1),
                          ('fp_info_uid=', rounds-1), ('fp_remote_info_rc=', rounds-1),
                          ('fp_executor_info=', rounds-1), ('fp_repeat_endpoint=', rounds-1)]:
        if sum(line.startswith(prefix) for line in lines) != count:
            raise ValueError(f'unexpected extra telemetry {prefix}')
    if not legacy:
        milestones = ['list_rc=0 stage=3', 'fp_executor_info=unsupported', 'fp_remote_property_rc=0',
                      'list_rc=0 stage=4', 'fp_repeat_endpoint=1 fp_repeat_property=1',
                      'fp_remote_property_ack=1']
        order = [lines.index(item) for item in milestones]
        if order != sorted(order):
            raise ValueError('unexpected executor lifecycle')
    properties = [line for line in lines if line.startswith('sensorInfo=')]
    if len(properties) != 2 or properties[0] != properties[1]:
        raise ValueError('remote property differs from direct result')
    if not (lines.index('fp_remote_property_ack=1') < lines.index('driver_released=1')
            < lines.index('executor_deaths=1')):
        raise ValueError('premature executor death')


if __name__ == '__main__':
    validate(Path(sys.argv[1]).read_text())
