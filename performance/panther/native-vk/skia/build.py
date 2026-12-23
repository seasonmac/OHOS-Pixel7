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
verify('thirdparty/skia/libskia_canvaskit.z.so','9d09f5c665b90f017903636fdf891e70cb638befab84bc873d1fbe45a2285d74')
rules=re.findall(r'^rule (?:cxx|cc|solink)\n(?:  .*\n)+',P('toolchain.ninja').read_text(),re.M)
assert len(rules)==3
main='pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'\n'+''.join(rules)
def add(name,s):
 global main
 path=P(w)/(name+'.ninja')
 path.write_text(s)
 main+='subninja '+str(path)+'\n'
sk=root/'third_party/skia/m133'
gni=(sk/'gn/gpu.gni').read_text()
files=[]
for k in ['gpu_vk_private','shared_vk_sources','vma_sources']:
 section=gni.split('skia_'+k+' = [')[1].split(']')[0]
 files+=re.findall(r'"\$_src/([^"]+\.cpp)"',section)
files+=['gpu/vk/vulkanmemoryallocator/VulkanMemoryAllocatorWrapper.cpp','gpu/ganesh/GrSurfaceProxy.cpp','gpu/ganesh/GrResourceCache.cpp']
n=P('obj/third_party/skia')
cc=(n/'m133/gpu.ninja').read_text().split('build ')[0]
cc=cc.replace('defines = ','defines = -DSK_VULKAN -DVK_USE_PLATFORM_OHOS -DSK_USE_VMA ').replace('include_dirs = ','include_dirs = -I../../third_party/vulkan-headers/include -I../../third_party/vma/include -I../../third_party/skia/m133/src/gpu/vk/vulkanmemoryallocator ')
ld=(n/'skia_canvaskit.ninja').read_text()
line=next(l for l in ld.splitlines() if ': solink ' in l)
inputs=line.split(': solink ')[1].split(' |')[0].split()
srcs=[]
for f in files:
 p=sk/'src'/f
 assert p.exists(),p
 obj=w+'/'+p.stem+'.o'
 srcs.append(f'build {obj}: cxx {p}')
 prev=[s for s in inputs if P(s).name==P(obj).name]
 if prev:
  assert len(prev)==1 and p.stem in ('GrSurfaceProxy','GrResourceCache'),prev
  inputs.remove(prev[0])
 inputs.insert(0,obj)
add('gpu',cc+'\n'.join(srcs)+'\n')
inputs.append('obj/third_party/vma/libvma_static.a')
name="libskia_canvaskit.z.so"
inputs=" ".join(inputs)
args=ld.split(line,1)[1].split('\nbuild ')[0]
args=re.sub(r'  output_dir = .*','  output_dir = '+w,args)
args=re.sub(r'cache-dir=[^ ]+','cache-dir='+w+'/cache',args)
dest=w+'/'+name
flags=''.join(l+'\n' for l in ld.split(line,1)[0].splitlines() if l.startswith(('target_output_name =','root_out_dir =','target_out_dir =','label_name =')))
flags=re.sub(r'root_out_dir = .*','root_out_dir = '+w,flags)
add(name,flags+'build '+dest+' '+w+'/lib.unstripped/'+dest+': solink '+inputs+args+'\n')
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j12','-k0','-f',work/'all.ninja'],env=env,check=True)
