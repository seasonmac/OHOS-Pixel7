"""Generate board configs from verified panther originals only."""
from pathlib import Path as P
import json,sys
root,out=map(P,sys.argv[1:])
out.mkdir(exist_ok=True)
for name in ['huks_service','i18n_service','appspawn','installs','aimgr','hdcd','updater_normal','memmgrservice','accountmgr','distributed_data','init.usb.configfs']:
 f=name+'.cfg'
 p=root/('vendor' if name=='init.usb.configfs' else 'system')/'etc/init'/f
 doc=json.loads(p.read_text())
 before=json.dumps(doc)
 for j in doc.get('jobs',[]):
  c=j['cmds']
  if name=='huks_service':
   c[:]=[s for s in c if s!='exec /system/bin/hks_compatibility_bin']
  if name=='i18n_service':
   c[:]=[s for s in c if s not in {'exec /system/bin/hmos_cust_'+x+'_mount' for x in ['timezone','taboo','libphonenumber']}]
  if name=='appspawn' and j['name']=='init':
   # CONFIG_CGROUP_PIDS is absent. Retain the appspawn directories.
   c[:]=[s for s in c if not ('mount cgroup none /dev/pids' in s or s.endswith(('/dev/pids/cgroup.procs','/dev/pids/tasks')))]
  if name=='memmgrservice' and j['name']=='init':
   j['name']='pre-init'  # before init creates its system/chipset mount namespaces
   assert 'mount cgroup none /dev/memcg memory' in c
   c.extend('mkdir /dev/memcg/'+g+' 0755 root root' for g in ('perf_sensitive','perf_critical','Camera'))
  if name=='init.usb.configfs':
   c[:]=[s for s in c if s!='mkdir /config/usb_gadget/g1/functions/fxfer.aoa']
  if name=='hdcd' and c==['reset hdcd']:
   c[:]=['start hdcd','trigger panther-hdc-${sys.usb.panther.phase}']
 if name=='hdcd':
  doc['jobs'].extend([
   {'name':'pre-init','cmds':['setparam sys.usb.panther.phase cold']},
   {'name':'param:panther-hdc-ready','condition':'bootevent.boot.completed=true','cmds':['setparam sys.usb.panther.phase live']},
   {'name':'panther-hdc-cold','cmds':['start hdcd']},
   {'name':'panther-hdc-live','cmds':['reset hdcd']}])
 if name=='updater_normal':
  # Panther misc ends exactly at the offset of UpdaterPara. Preserve the
  # service declaration but do not auto-launch an impossible parameter write.
  start,=[j for j in doc['jobs'] if j['cmds']==['start write_updater']]
  doc['jobs'].remove(start)
  assert doc['services'][0]['path']==['/system/bin/write_updater','updater_para']
  doc['services'][0]['start-mode']='condition'
 for svc in doc.get('services',[]):
  if name in ('appspawn','installs','aimgr') and svc.get('cgroup') is True:
   del svc['cgroup']
  if name in ('accountmgr','distributed_data') and 'writepid' in svc:
   svc['writepid']=[p for p in svc['writepid'] if p not in ('/dev/stune/foreground/tasks','/dev/blkio/foreground/tasks')]
   assert '/dev/cpuset/foreground/tasks' in svc['writepid']
 assert before!=json.dumps(doc),f
 (out/f).write_text(json.dumps(doc,indent=4)+'\n')
