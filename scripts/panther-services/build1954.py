"""Run in out/panther with an isolated work directory directly below it."""
from pathlib import Path as P
import os
import re
import shutil
import subprocess
import sys

work = P(sys.argv[1]).resolve()
if (work.parent != P.cwd() or not work.is_dir()
        or not re.fullmatch(r"fix1954\.[A-Za-z0-9]+", work.name)):
    raise SystemExit("Use mktemp -d in out/panther as described in README.md")
w = work.name
root = P('../..')
port = work
src = work/'src'
copied=set()
for line in (port/'patches/series').read_text().splitlines():
    project, patch = line.split()
    if not (35 <= int(patch[:4]) <= 40 or patch.startswith('0019-')): continue
    file = port/'patches'/patch
    for path in re.findall(r'^--- a/(.*)$',file.read_text(),re.M):
        dst = src/project/path
        dst.parent.mkdir(parents=True,exist_ok=True)
        if dst not in copied:
            shutil.copy(root/project/path,dst)
            copied.add(dst)
    subprocess.run(['git','apply','--no-index',file],cwd=src/project,check=True)
env = dict(os.environ)
env['PATH'] = str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def build(file):
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/file],check=True,env=env)
tools = P('toolchain.ninja').read_text()
rules = re.findall(r'^rule (?:cxx|cc|link|solink|alink)\n(?:  .*\n)+',tools,re.M)
assert len(rules)==5
main = 'pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'/sys\n'+''.join(rules)
def write(n,s):
    global main
    path=work/(n+'.ninja')
    path.write_text(s)
    main+='subninja '+str(path.relative_to(P.cwd()))+'\n'
def compile_unit(cc,unit):
    obj,rule,old=re.search(r'^build (\S+/'+unit+r'\.o): (cxx|cc) (\S+)',cc,re.M).groups()
    dest=w+'/'+unit+'.o'
    override=w+'/src/foundation/multimedia/audio_framework/frameworks/native/hdiadapter_new/include'
    flags=cc.split('build ')[0].replace('include_dirs = ',f'include_dirs = -I{override} -I{w}/src/foundation/communication/dsoftbus/core/bus_center/monitor/include -I{P(old).parent} ')
    dst=work/'src'/old[6:]
    if dst not in copied:
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(old,dst)
    write('cc_'+unit,flags+f'build {dest}: {rule} '+old.replace('../../',w+'/src/')+'\n')
    return obj,dest
def link(ld,units,static=False):
    rule='alink' if static else ('link' if ': link ' in ld else 'solink')
    line=next(l for l in ld.splitlines() if ': '+rule+' ' in l)
    name=line.split()[1].rstrip(':')
    inputs=line.split(': '+rule+' ')[1].split(' |')[0]
    for obj,dest in units:
        assert obj in inputs.split(),obj
        inputs=inputs.replace(obj,dest)
    args=ld.split(line,1)[1].split('\nbuild ')[0]
    args=re.sub(r'  output_dir = .*','  output_dir = '+w+'/bin',args).replace('cache-dir=thinlto-cache','cache-dir='+w+'/cache')
    dest=w+'/bin/'+P(name).name
    flags=ld.split('build ')[0]
    write(P(name).name,flags+'build '+dest+('' if static else (' exe.unstripped/' if rule=='link' else ' lib.unstripped/')+dest)+': '+rule+' '+inputs+args+'\n')
    return name,dest
def ninja(path):
    return P('obj/'+path+'.ninja').read_text()
h='base/security/huks/services/huks_standard/huks_service'
core=ninja(h+'/main/core/libhuks_service_core_standard_static')
link(ninja(h),[link(core,[compile_unit(core,'hks_plugin_adapter')],True)])
soft=ninja('foundation/communication/dsoftbus/core/frame/softbus_server')
link(soft,[compile_unit(soft,u) for u in ['auth_deviceprofile','lnn_decision_db','lnn_boot_event_monitor','lnn_ohos_account','lnn_init_monitor','bus_center_adapter','lnn_local_net_ledger']])
a=ninja('foundation/multimedia/audio_framework/frameworks/native/hdiadapter_new/hdiadapter_new')
units=['audio_running_lock']
for obj,source in re.findall(r'^build \S+/([^/ ]+)\.o: cxx (\S+)',a,re.M):
    if 'AudioRunningLock' in P(source).read_text() and obj not in units:
        units.append(obj)
print(units,flush=True)
link(a,[compile_unit(a,u) for u in units])
for path,u in [('base/update/updateservice/services/engine/updateservice','update_service'),
 ('base/update/updater/utils/write_updater','write_updater'),
 ('base/hiviewdfx/hitrace/interfaces/native/innerkits/hitrace_dump','hitrace_dump')]:
    n=ninja(path)
    link(n,[compile_unit(n,u)])
(work/'system.ninja').write_text(main)
build('system.ninja')
