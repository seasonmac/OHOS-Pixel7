from pathlib import Path
import shutil,subprocess,sys
sys.path.insert(0,str(Path('../../scripts').resolve()))
from phone162 import PARTS,geometry,super_image
from phone_p0 import digest,install,debug
from rs_incremental import require_hash,snapshot,BASE
r=Path('rollback'); c=Path('jsvm-final')
pins=dict(BASE)
pins['system.img']='b390f7c01e713b6604fe2b3ed19efc5cb2972660db6e77581e916b1221bf1e8b'
pins['vendor.img']='3464ace5c544a5bf88fd54220bb9312548fd988a221609a95c2e0ab0e447ea88'
for n,h in pins.items():require_hash(r/n,h)
data=(r/'lp.bin').read_bytes();geo=geometry(data)
if not (r/'super.img').exists():super_image(r,data,geo)
require_hash(r/'super.img','3491cb96ed576637f11923aede50040dee4368ca12d3aefad6e343c687366e97')
print('rollback',digest(r/'super.img'),flush=True)
c.mkdir()
for part in PARTS:shutil.copyfile(r/(part+'.img'),c/(part+'.img'))
img=c/'system.img'
ents={}
for row in Path('SHA256SUMS').read_text().splitlines():
 h,n=row.split();require_hash(Path(n),h)
 path='/system/lib64/'+('ndk/' if n=='libjsvm.so' else '')+n
 dst=Path('inputs')/path[1:];dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(n,dst)
 ents[path]=dict(mode='0o100644',uid=0,gid=0,sha256=h,label='u:object_r:system_lib_file:s0')
assert set(ents)=={'/system/lib64/ndk/libjsvm.so','/system/lib64/libv8_shared.so'}
added=set(ents)
for n,h in [('pcid.sc','704c9c833bf7dd999710731397a4e0ab85166f3a79cdc15e05b5ab7ea71ba660'),('syscap.json','d99a2668a12710216b96d6eb60e3e806527a3e5e957d2f1880d32d5a1aa7f0f3')]:
 require_hash(Path(n),h)
 path='/system/etc/'+n
 dst=Path('inputs')/path[1:];dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(n,dst)
 ents[path]=dict(mode='0o100644',uid=0,gid=0,sha256=h,label='u:object_r:system_etc_file:s0')
path='/system/etc/param/syscap.para'
debug(img,['dump '+path+' orig.para'],c.resolve())
require_hash(c/'orig.para','51e7144a0fca6a431be6decc6dcf60069beadb32d911a36a24a9e94270c99464')
old=(c/'orig.para').read_text()
line='const.SystemCapability.ArkCompiler.ANI=true\n'
assert old.count(line)==1 and 'ArkCompiler.JSVM' not in old
src=Path('inputs')/path[1:];src.parent.mkdir(exist_ok=True,parents=True)
src.write_text(old.replace(line,line+'const.SystemCapability.ArkCompiler.JSVM=true\n'))
ents[path]=dict(mode='0o100644',uid=0,gid=0,sha256=digest(src),label='u:object_r:system_etc_file:s0')
before=snapshot(img)
assert not added&set(before)
install(img,'system',Path('inputs'),ents,additions=added)
after=snapshot(img)
assert set(after)-set(before)==added
assert all(after[k]==v for k,v in before.items() if k not in ents)
for k,v in ents.items():
 assert v["label"] in str(after[k][5])
 print(k,after[k]);assert after[k][1:5]==(v['sha256'],0o644,0,0)
super_image(c,data,geo)
print('candidate',digest(c/'super.img'),digest(img),flush=True)
