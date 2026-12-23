"""Run in out/panther with an isolated work directory directly below it."""
from pathlib import Path as P
import hashlib
import os
import re
import shutil
import subprocess
import sys

work = P(sys.argv[1]).resolve()
if (work.parent != P.cwd() or not work.is_dir()
        or not re.fullmatch(r"panther-hilog\.[A-Za-z0-9]+", work.name)):
    raise SystemExit("Use mktemp -d in out/panther as described in README.md")
w = work.name
root = P('../..')
port = P(__file__).resolve().parents[2]
src = work/'src'
for line in (port/'patches/series').read_text().splitlines():
    project, patch = line.split()
    if not patch.startswith(('0008-', '0009-', '0010-', '0011-', '0012-', '0013-')):
        continue
    file = port/'patches'/patch
    for path in re.findall(r'^--- a/(.*)$',file.read_text(),re.M):
        dst = src/project/path
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(root/project/path,dst)
    subprocess.run(['git','apply','--no-index',file],cwd=src/project,check=True)
base = P('codex-h144')
expected = 'fdcb32e37301e5c6284ab2a608f596ed9d72728bd4639222455c58ff333d5cfd'
if hashlib.sha256((base/'libdisplay_composer_vendor.z.so').read_bytes()).hexdigest() != expected:
    raise SystemExit("Unexpected H144 display baseline")
shutil.copytree(base/'display_device',work/'display_device',dirs_exist_ok=True)
subprocess.run(['git','apply','--no-index',port/'scripts/hilog-fix/h144.patch'],cwd=work,check=True)
for file in ['trial.ninja','one.ninja']:
    (work/file).write_text((base/file).read_text().replace(str(base),w))
env = dict(os.environ)
env['PATH'] = str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def build(file):
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/file],check=True,env=env)
tools = P('toolchain.ninja').read_text()
rules = re.findall(r'^rule (?:cxx|cc|link|solink)\n(?:  .*\n)+',tools,re.M)
assert len(rules)==4
main = 'pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'/sys\n'+''.join(rules)
data = 'foundation/distributeddatamgr/datamgr_service/services/distributeddataservice/'
hic = 'base/hiviewdfx/hicollie/'
targets = [
    ('base/startup/appspawn/standard/'+x,'appspawn_kickdog',None)
    for x in ('appspawn','nwebspawn')
] + [
    ('base/hiviewdfx/faultloggerd/services/faultloggerd','kernel_snapshot_task',None),
    (hic+'interfaces/native/innerkits/libhicollie','watchdog_inner',hic+'frameworks/native/libhicollie_source'),
    ('foundation/resourceschedule/qos_manager/qos/qos','qos_interface',None),
    (data+'service/distributeddatasvc','qos_manager',data+'adapter/qos/distributeddata_qos'),
    ('drivers/interface/display/composer/v1_5/libdisplay_composer_hdi_impl_1.5','display_composer_interface',None),
]
def ninja(name):
    return P('obj/'+name+'.ninja').read_text()
for target,unit,source in targets:
    cc = ninja(source or target)
    ld = ninja(target)
    obj,rule,original = re.search(r'^build (\S+/'+unit+r'\.o): (cxx|cc) (\S+)',cc,re.M).groups()
    output = w+'/'+target.split('/')[-1]+'.o'
    new = original.replace('../../',w+'/src/')
    if unit=='display_composer_interface':
        new=original
    nf = output+'.ninja'
    flags = cc.split('build ')[0]
    flags = flags.replace('include_dirs = ', 'include_dirs = -I'+w+'/src/drivers/interface/display/composer -I'+str(P(original).parent)+' ')
    P(nf).write_text(flags+'build '+output+': '+rule+' '+new+'\n')
    main+='subninja '+nf+'\n'
    link = re.search(r'^build (\S+) (\S+): (solink|link) (.*?)(?= \||\n)',ld,re.M)
    name,debug,rule,inputs = link.groups()
    if obj not in inputs.split():
        raise ValueError(f'{obj} missing from link inputs for {target}')
    debugdir = 'lib.unstripped' if rule=='solink' else 'exe.unstripped'
    flags = ld.split('build ')[0]
    args = ld[ld.index('\n',link.start()):].split('\nbuild ')[0]
    args = re.sub(r'  output_dir = .*','  output_dir = '+w+'/bin',args)
    args = args.replace('cache-dir=thinlto-cache','cache-dir='+w+'/cache')
    dest=w+'/bin/'+P(name).name
    nf=output+'.link.ninja'
    P(nf).write_text(flags+f'build {dest} {debugdir}/{dest}: {rule} '+inputs.replace(obj,output)+args)
    main+='subninja '+nf+'\n'
(work/'system.ninja').write_text(main)
build('system.ninja')
build('trial.ninja')
