"""Build a panther runtime with a local-only map module in isolated output."""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

oh = Path(os.environ['OHOS_ROOT']).resolve()
product = oh / 'out/panther'
src = oh / 'foundation/ability/ability_runtime/frameworks/native/runtime/js_module_reader.cpp'
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
here = Path(__file__).resolve().parent
target = 'ability/ability_runtime/libruntime.z.so'
for path, digest in {
    product / target: '160130a198462872bd8e534c9a9142ee46319ae61342ab6e7642b12aa71a7be0',
    src: '4c367533537c091a7f28d2bb0ef50f0eba7dc940d6b4334cbaf1aaf1797ce29e',
}.items():
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected runtime baseline: {path}')
shutil.copyfile(src, out / src.name)
subprocess.run(['patch', '--fuzz=0', '-p1', '-i', here / 'reader.patch'], cwd=out, check=True)
records = 'com.huawei.hms.mapservice.kit/mapLibrary/ets/'
with (out/'modules.txt').open('w') as spec:
    for name in ('map', 'mapCommon', 'MapComponent'):
        print(f'{here}/{name}.js;{records}{name};esm;{name}.js;mapLibrary', file=spec)
subprocess.run([product/'clang_x64/arkcompiler/ets_frontend/es2abc', '--merge-abc',
                '--target-api-version', '23', '--output', 'modules.abc', '@modules.txt'],
               cwd=out, check=True)
abc = (out/'modules.abc').read_bytes()
if not abc.startswith(b'PANDA') or len(abc) > 65536:
    raise ValueError('Unexpected map ABC')
(out/'panther_map.inc').write_text(','.join(map(str, abc)))
ninja = oh / 'prebuilts/build-tools/linux-x86/bin/ninja'
commands = subprocess.check_output([ninja, '-w', 'dupbuild=warn', '-t', 'commands', target],
                                   cwd=product, text=True, stderr=out.joinpath("ninja.log").open("w")).splitlines()
spec = (product/'obj/foundation/ability/ability_runtime/interfaces/inner_api/runtime/runtime.ninja').read_text()
inputs = spec.split(': solink ')[1].split(' |')[0].split()
unit, = [item for item in inputs if item.endswith('/runtime/' + src.stem + '.o')]
cc, = [shlex.split(c) for c in commands if c.endswith(' -o '+unit)]
cc[cc.index('-MF')+1] = out/(src.stem+'.d')
cc[cc.index('-c')+1] = out/src.name
cc[-1] = out/(src.stem+'.o')
cc[2:2] = ['-I'+str(src.parent)]
subprocess.run(cc, cwd=product, check=True)
inputs[inputs.index(unit)] = str(cc[-1])
link = shlex.split(commands[-1])
link[0] = sys.executable
for i, arg in enumerate(link):
    link[i] = arg.replace('./lib.unstripped/'+target, str(out/'unstripped.so')).replace(
        'ability/ability_runtime/libruntime.z.so', str(out/'libruntime.z.so'))
link = [arg for arg in link if not arg.startswith('-Wl,--thinlto-cache')]
with (product/'toolchain.ninja').open() as rules:
    for line in rules:
        if line.strip() == 'rule solink':
            break
    response = next(line for line in rules if line.startswith('  rspfile_content = ')).split(' = ',1)[1]
response = response.replace('${in}', ' '.join(inputs))
for key in ('libs', 'solibs'):
    response = response.replace('${'+key+'}', spec.split('  '+key+' = ',1)[1].splitlines()[0])
(out/'libruntime.z.so.rsp').write_text(response)
subprocess.run(link, cwd=product, check=True)
lib = out/'libruntime.z.so'
print(hashlib.sha256(lib.read_bytes()).hexdigest(), lib)
