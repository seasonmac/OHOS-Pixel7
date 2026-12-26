from pathlib import Path
import hashlib,shutil,sys,os,subprocess
sys.path.insert(0,str(Path(os.environ.get('PANTHER_TOOLS','../../scripts')).resolve()))
from phone162 import PARTS,geometry,super_image
from phone_p0 import digest,install,debug
from rs_incremental import require_hash,BASE,snapshot
r=Path('../jsvm01/jsvm03'); c=Path('candidate')
pins=dict(BASE)
pins['system.img']='9602a4e3870ebc0359078c4fd27f1264616ff4217bc1264fee466b1e8b156860'
pins['vendor.img']='3464ace5c544a5bf88fd54220bb9312548fd988a221609a95c2e0ab0e447ea88'
require_hash(r/'super.img','46a8c5ed97142e8e115efd7883ba986f5c6a75346c58d4de9bbcc29e76e66990')
lp=Path('../jsvm01/rollback/lp.bin');require_hash(lp,BASE['lp.bin']);data=lp.read_bytes()
c.mkdir()
for part in PARTS:
 n=part+'.img';require_hash(r/n,pins[n]);shutil.copyfile(r/n,c/n)
img=c/'system.img'
before=snapshot(img)
inputs=Path('inputs')
abc='/system/etc/abc/collaboration'
para='/system/etc/param/syscap.para'
assert abc not in before
assert before[para][1]=='3187d922f067a358e3d8130ec75fde3bd5335f831f1202c9f5023c426c7460ae'
(c/'label').write_bytes(b'u:object_r:system_etc_file:s0\0')
debug(img,['dump '+para+' orig.para','mkdir '+abc,'sif '+abc+' mode 040755','sif '+abc+' uid 0','sif '+abc+' gid 0','ea_set -f label '+abc+' security.selinux'],c.resolve(),True)
old=(c/'orig.para').read_text()
key='const.SystemCapability.Collaboration.RemoteCommunication=true\n'
assert key not in old
Path('syscap.para').write_text(old.rstrip('\n')+'\n'+key)
paths={'rcp.abc':abc+'/rcp.abc','syscap.json':'/system/etc/syscap.json','pcid.sc':'/system/etc/pcid.sc'}
sums={l.split()[1]:l.split()[0] for l in Path('SHA256SUMS').read_text().splitlines()}
assert paths.keys()==sums.keys()
for n,h in sums.items():require_hash(Path(n),h)
paths['syscap.para']=para
entries={}
for n,path in paths.items():
 dst=inputs/path[1:];dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(n,dst)
 entries[path]=dict(mode='0o100644',uid=0,gid=0,sha256=digest(dst),label='u:object_r:system_etc_file:s0')
install(img,'system',inputs,entries,additions={paths['rcp.abc']})
after=snapshot(img)
diff={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
assert diff==set(entries)|{abc},diff
assert after[abc][2:]==before['/system/etc/abc'][2:]
for path,v in entries.items():
 assert v['label'] in str(after[path][5]) and after[path][1:5]==(v['sha256'],0o644,0,0)
 print(path,after[path])
super_image(c,data,geometry(data))
print('candidate',digest(c/'super.img'),digest(img))
