"""Pixel 7 Trusty-only profile. Input is the unmodified on-device tree."""
import json
from pathlib import Path
import sys
root,out=map(Path,sys.argv[1:])
out.mkdir(exist_ok=True,parents=True)
for name in ('cadaemon','teecd','panther'):
    cfg=name+'.cfg'
    doc=json.loads((root/('vendor' if name=='panther' else 'system')/'etc/init'/cfg).read_text())
    jobs={j['name']:j for j in doc['jobs']}
    if name=='panther':
        assert not any('at24.ko' in c or 'google-charger.ko' in c for j in doc['jobs'] for c in j['cmds'])
        jobs['init']['cmds'].insert(0,'insmod /vendor/modules/at24.ko')
        jobs['boot']['cmds'][:0]=['insmod /vendor/modules/google-'+m+'.ko' for m in ('battery','cpm','charger')]
    else:
        init=jobs['init']
        assert all(any(p in c for p in ('/sec_storage','/dev/tc_','/sys/kernel/tui/c_state')) for c in init['cmds'])
        doc['jobs'].remove(init)
        if name=='teecd':
            assert jobs['early-fs']['cmds']==['start teecd'] and doc['services'][0]['name']==name
            doc['jobs'].remove(jobs['early-fs'])
            doc['services'][0]['start-mode']='condition'
    (out/cfg).write_text(json.dumps(doc,indent=2)+'\n')
