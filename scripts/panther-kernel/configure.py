"""Generate changes from the live vendor files without replacing unrelated board settings."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
modules = [line.split()[1] for line in (root / 'modules.sha').read_text().splitlines()]
board = json.loads(Path('panther.cfg').read_text())
usb = json.loads(Path('usb.cfg').read_text())
job, = [j for j in board['jobs'] if j['name'] == 'boot']
commands = job['cmds']
index = commands.index('insmod /vendor/modules/google_bcl.ko')
loads = ['insmod /vendor/modules/' + name for name in modules]
if any(cmd in commands for cmd in loads):
    raise ValueError('Check existing power meter load order')
commands[index:index] = loads
probe, = [s for s in usb['services'] if s['name'] == 'binderprobe']
probe['once'] = 1
Path('panther.new').write_text(json.dumps(board, indent=2) + '\n')
Path('usb.new').write_text(json.dumps(usb))
