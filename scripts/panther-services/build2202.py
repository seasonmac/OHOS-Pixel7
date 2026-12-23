"""From fresh14 out/panther: python3 fix2202.XXXXXXXX/build2202.py fix2145.XXXXXXXX"""
from pathlib import Path as P
import sys
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'fix2202\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==digest,p
base=P(sys.argv[1])
assert base.parent==P('.') and re.fullmatch(r'fix2145\.[a-zA-Z0-9]+',base.name)
verify(base/'librender_service.z.so','d6178e8f1dc5d9b739318f3421e709182c516ecda3b7d6ec4d545c95c39f4a0f')
verify(base/'librender_service_base.z.so','97a0221727334da55088f73bbe71216e68dc048bb4a16a4267e0227c9167f855')
files={}
for line in (work/'patches/series').read_text().splitlines():
 project,patch=line.split()
 if patch[:4] not in ['0044','0045']:continue
 diff=(work/'patches'/patch).read_text()
 for name in re.findall(r'^--- a/(.*)$',diff,re.M):
  p=P(name)
  src=root/project/name
  dst=P(w)/'src'/project/name
  dst.parent.mkdir(parents=True,exist_ok=True)
  dst.write_text(src.read_text())
  files[p.stem]=dst
 sp.run(['git','apply','--no-index','-'],input=diff,text=True,cwd=work/'src'/project,check=True)
assert len(files)==3
rules=re.findall(r'^rule (?:cxx|cc|solink)\n(?:  .*\n)+',P('toolchain.ninja').read_text(),re.M)
assert len(rules)==3
main='pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'\n'+''.join(rules)
def add(name,s):
 global main
 path=P(w)/(name+'.ninja')
 path.write_text(s)
 main+='subninja '+str(path)+'\n'
def unit(cc,stem):
 obj,rule,src=re.search(r'^build (\S+/'+stem+r'\.o): (cxx|cc) (\S+)',cc,re.M).groups()
 dst=w+'/'+stem+'.o'
 flags=cc.split('build ')[0].replace('include_dirs = ',f'include_dirs = -I{P(src).parent} ')
 add(stem,flags+f'build {dst}: {rule} {files[stem]}\n')
 return obj,dst
def link(ld,units):
 line=next(l for l in ld.splitlines() if ': solink ' in l)
 name=P(line.split()[1]).name
 inputs=line.split(': solink ')[1].split(' |')[0]
 for old,new in units:
  assert old in inputs.split(),old
  inputs=inputs.replace(old,new)
 args=ld.split(line,1)[1].split('\nbuild ')[0]
 args=re.sub(r'  output_dir = .*','  output_dir = '+w,args)
 args=re.sub(r'cache-dir=[^ ]+','cache-dir='+w+'/cache',args)
 dest=w+'/'+name
 flags=''.join(l+'\n' for l in ld.split(line,1)[0].splitlines() if l.startswith(('target_output_name =','root_out_dir =','target_out_dir =','label_name =')))
 flags=re.sub(r'root_out_dir = .*','root_out_dir = '+w,flags)
 add(name,flags+'build '+dest+' '+w+'/lib.unstripped/'+dest+': solink '+inputs+args+'\n')
def read(s):return P(s+'.ninja').read_text()
g='obj/foundation/graphic/graphic_2d/rosen/modules/'
def old(name):return (base/(name+'.z.so.ninja')).read_text()
link(old('librender_service'),[unit(read(g+'render_service/librender_service'),'rs_uni_render_util')])
link(old('librender_service_base'),[
 unit(read(g+'render_service_base/src/platform/ohos/rosen_ohos_sources'),'rs_render_service_connect_hub'),
 unit(read(g+'render_service_base/render_service_base_src'),'rs_dirty_region_manager')])
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/'all.ninja'],env=env,check=True)
