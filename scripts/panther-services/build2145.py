"""From fresh14 out/panther: python3 fix2145.XXXXXXXX/build2145.py"""
from pathlib import Path as P
import subprocess as sp, os, re, hashlib, shutil
work=P(__file__).resolve().parent
w=work.name
assert work.parent==P.cwd() and re.fullmatch(r'fix2145\.[a-zA-Z0-9]+',w)
root=P('../..')
env=dict(os.environ)
env['PATH']=str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def verify(p,digest):
 assert hashlib.sha256(P(p).read_bytes()).hexdigest()==digest,p
verify('codex-a151/libaudio_render_adapter.z.so','4200beb634a13b3408fd8ba04737ea3abf124fe951c0b8fe38f787fdc3cfc0c9')
verify('multimedia/audio_framework/libaudio_process_service.z.so','160d202f56ff09b26d8f65d52f53959dae32e692024e2a2b287413c02b2ad1bf')
verify('codex-b91/librender_service_base.z.so','a9b8faf2e98ec88ef1be106baef3e6ddd5f46241ac3ce7ba60bd1a29295ba58b')
verify('codex-r143/librender_service.z.so','d65e6953283e3ef7366f3326e801e296fa55b2a442e6ba21ba3dde4b86b26a1c')
files={}
for line in (work/'patches/series').read_text().splitlines():
 project,patch=line.split()
 if patch[:4] not in ['0041','0042','0043']:continue
 diff=(work/'patches'/patch).read_text()
 for name in re.findall(r'^--- a/(.*)$',diff,re.M):
  p=P(name)
  src={'alsa_snd_render.c':P('codex-a151')/p.name,'rs_surface_frame_ohos_raster.cpp':P('codex-b91')/p.name}.get(p.name,root/project/name)
  dst=P(w)/'src'/project/name
  dst.parent.mkdir(parents=True,exist_ok=True)
  dst.write_text(src.read_text())
  files[p.stem]=dst
 sp.run(['git','apply','--no-index','-'],input=diff,text=True,cwd=work/'src'/project,check=True)
assert len(files)==7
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
audio=read('obj/foundation/multimedia/audio_framework/services/audio_service/audio_process_service')
link(audio,[unit(audio,s) for s in ['renderer_in_server','audio_process_in_server']])
hal=read('codex-a151/audio_render_adapter')
hal=hal.replace('codex-a151/alsa_snd_render.c',str(files['alsa_snd_render']))
hal=hal.replace('codex-a151/audio_render_adapter_alsa_snd_render.o',w+'/alsa_snd_render.o')
add('alsa',hal.split('build codex-a151/libaudio_render_adapter')[0].split('build codex-a151/audio_render_adapter_audio_common.o')[0]+f'build {w}/alsa_snd_render.o: cc {files["alsa_snd_render"]}\n')
link(hal,[])
g='obj/foundation/graphic/graphic_2d/rosen/modules/render_service/'
rs=read(g+'librender_service')
composer=read(g+'composer/librender_composer')
link(read('codex-r143/trial'),[unit(rs,'rs_surface_watermark'),unit(composer,'rs_base_render_util'),unit(composer,'hdi_layer')])
link(read('codex-b91/trial'),[unit(read('codex-b91/one'),'rs_surface_frame_ohos_raster')])
(work/'all.ninja').write_text(main)
sp.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/'all.ninja'],env=env,check=True)
