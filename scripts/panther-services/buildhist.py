from pathlib import Path as P
import sys
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'fixhist\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==digest,p

project="base/hiviewdfx/hiviewdfx_api_metrics"
rel=P("manager/innerkits/src/plugin_interface.cpp")
verify("hiviewdfx/api_metrics/libhistogrammanager.z.so","96eff5395239225ea56c2ac4f28bbd9ca8d7adbc56297c24cab190adf9e62a00")
dst=P(w)/"src"/rel
dst.parent.mkdir(parents=True)
shutil.copyfile(root/project/rel,dst)
sp.run(["git","apply","--no-index",work/"0046-optional-histogram-plugin.patch"],cwd=work/"src",check=True)
files={"plugin_interface":dst}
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

n=read("obj/"+project+"/histogrammanager")
link(n,[unit(n,"plugin_interface")])
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/'all.ninja'],env=env,check=True)
