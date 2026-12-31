"""Isolated appspawn build using the matching panther objects."""
from pathlib import Path
import hashlib
import shlex
import subprocess
import sys

prod = Path(sys.argv[1]).resolve()
oh = prod.parents[1]
out = Path(sys.argv[2]).resolve()
out.mkdir()
target = 'startup/appspawn/libappspawn_common.z.so'
base = prod / target
tools = oh / 'prebuilts/clang/ohos/linux-x86_64/llvm/bin'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if sha(base) != '59ea5c808d7223a2bcc6eda0029db73804187caf11a07fd0138b2023fe908dff':
    sys.exit('unexpected appspawn product baseline')
ninja = oh / 'prebuilts/build-tools/linux-x86/bin/ninja'
with (out/'ninja.log').open('w') as log:
    cmds = subprocess.check_output([ninja, '-w', 'dupbuild=warn', '-t', 'commands', target],
                                   cwd=prod, stderr=log, text=True).splitlines()
spec = (prod/'obj/base/startup/appspawn/modules/common/appspawn_common.ninja').read_text()
inputs = spec.split(': solink ')[1].split(' |')[0].split()
link = shlex.split(cmds[-1])
link[0] = sys.executable
rules = (prod/'toolchain.ninja').read_text().split('rule solink\n',1)[1]
rsp = rules.split('  rspfile_content = ',1)[1].splitlines()[0]
for key in ('libs', 'solibs', 'frameworks', 'swiftmodules'):
    if '  '+key+' = ' not in spec:
        rsp = rsp.replace('${'+key+'}', '')
        continue
    rsp = rsp.replace('${'+key+'}',spec.split('  '+key+' = ',1)[1].splitlines()[0])
unit, = [obj for obj in inputs if obj.endswith('/appspawn_common.o')]
src = oh / 'base/startup/appspawn/modules/common/appspawn_common.c'
if sha(src) != '77f1b7a15aa050abc4d7a650afa46a107723af85bd466161567c6716a40ffe60':
    sys.exit('unexpected appspawn source')
patched = out / src.name
code = src.read_text()
hook = 'static int SpawnGetSpawningFlag(AppSpawnMgr *content, AppSpawningCtx *property)\n{'
preload = 'static int SpawnLoadConfig(AppSpawnMgr *content)\n{'
if code.count(hook) != 1 or code.count(preload) != 1:
    sys.exit('unexpected parent hook')
code = code.replace(hook, '#include "launch_mif.h"\n\n' + hook + """
    if (IsAppSpawnMode(content)) {
        LaunchMifTry(GetBundleName(property), GetProcessName(property));
    }""")
patched.write_text(code.replace(preload, preload + """
    if (IsAppSpawnMode(content)) {
        LaunchMifRecover();
    }"""))
cc, = [shlex.split(cmd) for cmd in cmds if cmd.endswith(' -o ' + unit)]
cc[cc.index('-MF') + 1] = out / 'launch.d'
if cc[-4] != '-c' or not cc[-3].endswith('/appspawn_common.c'):
    sys.exit('unexpected compile command')
cc[-3], cc[-1] = patched, out / 'launch.o'
cc[-4:-4] = ['-iquote', str(Path(__file__).resolve().parent), '-iquote', str(src.parent)]
subprocess.run(cc, cwd=prod, check=True)
# Same cached objects for both links. Keep all outputs outside out/panther.
for kind in ('control', 'candidate'):
    dst = out/kind
    dst.mkdir()
    objs = inputs.copy()
    if kind == 'candidate':
        objs[objs.index(unit)] = str(out / 'launch.o')
    path = dst/base.name
    Path(str(path)+'.rsp').write_text(rsp.replace('${in}', ' '.join(objs)))
    args = [arg.replace('./lib.unstripped/'+target, str(dst/'debug.so')).replace(target, str(path))
            for arg in link if not arg.startswith('-Wl,--thinlto-cache')]
    if args[args.index('-o')+1] != str(dst/'debug.so') or '--output='+str(path) not in args:
        sys.exit('unexpected linker command')
    subprocess.run(args, cwd=prod, check=True)
    print(kind, sha(path))


def abi(p):
    dyn = subprocess.check_output([tools/'llvm-readelf','-d',p],text=True)
    nm = subprocess.check_output([tools/'llvm-nm','-D','-P',p],text=True)
    return ([x.split('[')[-1].split(']')[0] for x in dyn.splitlines() if 'NEEDED' in x or 'SONAME' in x],
            {tuple(x.split()[:2]) for x in nm.splitlines()})


control = out/'control'/base.name
candidate = out/'candidate'/base.name
libs, symbols = abi(base)
if sha(control) != sha(base) or abi(control) != (libs, symbols):
    sys.exit('control is not bit-identical')
if abi(candidate) != (libs, symbols):
    print(abi(candidate)[1] ^ symbols)
    sys.exit('unexpected ABI change')
print('control and ABI verified')
