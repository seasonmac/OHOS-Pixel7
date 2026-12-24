"""Add the verified LWIS stack to snap02 after normal system startup."""
import json
from pathlib import Path
import sys
import tempfile

from capture_incremental import assemble, require
from lwis_check import MODULES, check
from snapshot_incremental import OPTICAL

SNAP = dict(OPTICAL, **{
    'super.img': '83aeffa3b75e884e9fd3a4f3bfe613f3516d0dc34e7506e4431706cecef9d49a',
    'system.img': 'f1a987170ee523037234c01f2405841a46b8892c11cd283ddb0b387dac372aff',
})
CONFIG = '/vendor/etc/init/panther.cfg'


def configure(old, names=MODULES):
    data = json.loads(old)
    job, = [j for j in data['jobs'] if j.get('name') == 'param:panther_performance_ready']
    require(job['condition'] == 'bootevent.boot.completed=true', 'boot trigger')
    for name in names:
        require(name.encode() not in old, 'already configured '+name)
        job['cmds'].append('insmod /vendor/modules/'+name)
    return (json.dumps(data, indent=2)+'\n').encode()


def build(current, lp, artifacts, dest):
    with tempfile.TemporaryDirectory() as work:
        modules = Path(work)/'modules'
        check(current, artifacts/'Module.symvers', modules)
        changes = [(CONFIG, configure, 'vendor_etc_file')]
        for name in MODULES:
            changes.append(('/vendor/modules/'+name, lambda _, n=name: (modules/n).read_bytes(), 'vendor_file'))
        assemble(current, lp, artifacts, dest, SNAP, changes, 'lwis.json', extra_modules=MODULES)


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
