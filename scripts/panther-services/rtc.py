"""Generate the init job for the separate R152 vendor overlay from the installed file."""
import hashlib
import json
from pathlib import Path

module = Path('rtc-s2mpg12.ko')
if hashlib.sha256(module.read_bytes()).hexdigest() != '90ab45d7720c69178600c2fdbf6da09c11dfca01739cee46a1eeaa259e92cb52':
    raise ValueError('RTC module differs from verified GS201 baseline')
cfg = json.loads(Path('panther.cfg').read_text())
job = {'name': 'init', 'cmds': ['insmod /vendor/modules/rtc-s2mpg12.ko']}
if any(j['name'] == 'init' or 'rtc-s2mpg12.ko' in str(j) for j in cfg['jobs']):
    raise ValueError('Review existing RTC/init job before merging')
cfg['jobs'].insert(0, job)
Path('panther.new').write_text(json.dumps(cfg, indent=2) + '\n')
