"""Relink the NAPI HTTP module for the Sohu namespace only."""
from pathlib import Path
import hashlib
import shlex
import subprocess
import sys

prod = Path(sys.argv[1]).resolve()
oh = prod.parents[1]
out = Path(sys.argv[2]).resolve()
target = 'communication/netstack/libhttp.z.so'
base = prod / target
tools = oh / 'prebuilts/clang/ohos/linux-x86_64/llvm/bin'
replace = {
    'thirdparty/curl/libcurl_shared_http3.z.so': 'thirdparty/curl/libcurl_shared.z.so',
    'communication/netstack/libhttp_interceptor.z.so': 'communication/netstack/libhttp_interceptor_http.z.so',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if sha(base) != '0bb96d6e0a5af78924c53be06ad24c6e23be98edd85921a4b3a5425e345ce0b1':
    sys.exit('unexpected HTTP product baseline')
ninja = oh / 'prebuilts/build-tools/linux-x86/bin/ninja'
with (out/'ninja.log').open('w') as log:
    cmds = subprocess.check_output([ninja, '-w', 'dupbuild=warn', '-t', 'commands', target],
                                   cwd=prod, stderr=log, text=True).splitlines()
spec = (prod/'obj/foundation/communication/netstack/frameworks/js/napi/http/http.ninja').read_text()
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
# Same cached objects for both links. Keep all outputs outside out/panther.
for kind in ('control', 'candidate'):
    dst = out/kind
    dst.mkdir()
    objs = inputs.copy()
    if kind == 'candidate':
        for old, new in replace.items():
            if objs.count(old) != 1:
                sys.exit('missing ' + old)
            objs[objs.index(old)] = new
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
for old, new in replace.items():
    libs[libs.index(Path(old).name)] = Path(new).name
# The non-http3 curl uses versioned imports. Keep everything else identical.
symbols = {(name + "@8.4.0.1" if name.startswith("curl_") and kind == "U" else name, kind)
           for name, kind in symbols}
if abi(candidate) != (libs, symbols):
    sys.exit('unexpected HTTP ABI difference')
print('verified bit-identical control, symbols and dependency pair')
