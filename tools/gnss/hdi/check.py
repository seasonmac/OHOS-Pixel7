"""Accept the remote service and private implementation independently."""
from pathlib import Path
import re
import sys


def inspect(log, require_config=False):
    lines = log.splitlines()
    if lines[-1:] != ['HDI_PROBE_DONE'] or lines.count('HDI_PROBE_DONE') != 1:
        raise ValueError('incomplete GNSS HDI probe')
    rows = [s for s in lines if s.startswith(('manager=', 'instance=', 'remote_config_rc=', 'remote_exit=',
                                             'adapter_table=', 'local_exit='))]
    local = ['instance=local version_rc=0 major=2 minor=0', 'adapter_table=96 local_config_rc=0',
             'local_exit=0']
    if rows[-3:] != local:
        raise ValueError('private HDI instance or adapter failed')
    remote = rows[:-3]
    if not remote or not re.fullmatch(r'manager=1 list_rc=-?\d+ listed=[01] descriptor_rc=-?\d+ described=[01]', remote[0]):
        raise ValueError('HDI manager unavailable')
    expected = ['instance=remote version_rc=0 major=2 minor=0']
    if require_config or any(r.startswith('remote_config_rc=') for r in remote):
        expected.append('remote_config_rc=0')
    if remote[1:] == expected + ['remote_exit=0']:
        return True
    if remote[1:] == ['remote_exit=11'] and 'list_rc=0 listed=0 ' in remote[0] and remote[0].endswith('described=0'):
        return False
    raise ValueError('remote HDI lookup or version failed')


if __name__ == '__main__':
    try:
        available = inspect(Path(sys.argv[1]).read_text(), '--config' in sys.argv[2:])
    except ValueError as exc:
        sys.exit(str(exc))
    print('private_hdi=verified remote_hdi=' + ('verified' if available else 'not_discovered'))
    sys.exit(0 if available else 11)
