from pathlib import Path as P
import sys
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'diag162\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 allowed = {digest}
 if os.environ.get('PANTHER_SOURCE_PROFILE') == 'phone24':
  fresh = {'thirdparty/skia/libskia_canvaskit.z.so':'4f325e6041412c37e5321ef8f763260b8f515958d932f52fe0b56eb35d9ce86b',
           'graphic/graphic_2d/libEGL.so':'2862e93d2006cc4254cb747074cb7bac8fc5b76700192bd4c3c7110ea33e4f85'}
  if str(p) in fresh:
   allowed = {fresh[str(p)]}
 if hashlib.sha256(P(p).read_bytes()).hexdigest() not in allowed:
  raise ValueError('unexpected build input: '+str(p))
files={}
cc=P("obj/foundation/graphic/graphic_2d/frameworks/opengl_wrapper/EGL.ninja").read_text()
src=root/"foundation/graphic/graphic_2d/frameworks/opengl_wrapper/src/EGL/egl_wrapper_loader.cpp"
verify(src,"42787485de80ab832219e69d9246b53e1459a8695c66e83b54115b3aab943945")
verify("graphic/graphic_2d/libEGL.so","7ec5bbf46869c1f9d6863c434c382f702c0505a8461e8085df2fae84bc74e812")
# Panther selects the dispatch library at build time. appspawn may load it
# before the device node exists. The kernel checks access on actual open.
s=src.read_text()
for name in ('EGL','GLESv1','GLESv2','GLESv3'):
 key='"lib'+name+'_impl.so"'
 assert s.count(key)==1
 s=s.replace(key,'"libpanther_egl.so"')
files['egl_wrapper_loader']=P(w)/src.name
files['egl_wrapper_loader'].write_text(s)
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
 if stem not in files or files[stem].suffix=='.h':
  files[stem]=src
 dst=w+'/'+stem+'.o'
 flags=cc.split('build ')[0].replace('include_dirs = ',f'include_dirs = -I{w} -I{P(src).parent} ')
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



link(cc,[unit(cc,'egl_wrapper_loader')])
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j12','-k0','-f',work/'all.ninja'],env=env,check=True)
