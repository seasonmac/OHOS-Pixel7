"""Build the panther musl with product stack size and the public GLES path alias."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

oh = Path(os.environ['OHOS_ROOT']).resolve()
product = oh / 'out/panther'
here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
root.mkdir(parents=True, exist_ok=False)
ninja = oh / 'prebuilts/build-tools/linux-x86/bin/ninja'


def build(name, src, target, specfile, unit_dir, base_sha, source_sha):
    out = root/name
    out.mkdir()
    for path, digest in [(product/target, base_sha), (src, source_sha)]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Unexpected panther baseline: {path}')
    shutil.copyfile(src, out / src.name)
    subprocess.run(['patch', '--fuzz=0', '-p1', '-i', here / (name+'.patch')], cwd=out, check=True)
    with (out/'ninja.log').open('w') as log:
        commands = subprocess.check_output([ninja, '-w', 'dupbuild=warn', '-t', 'commands', target],
                                           cwd=product, text=True, stderr=log).splitlines()
    spec = (product/specfile).read_text()
    inputs = spec.split(': solink ')[1].split(' |')[0].split()
    leaf = Path(target).name
    unit, = [item for item in inputs if item.endswith(f'/{unit_dir}/' + src.stem + '.o')]
    cc, = [shlex.split(c) for c in commands if c.endswith(' -o '+unit)]
    cc[cc.index('-MF')+1] = out/(src.stem+'.d')
    cc[cc.index('-c')+1] = out/src.name
    cc[-1] = out/(src.stem+'.o')
    cc[2:2] = ['-I'+str(src.parent)]
    subprocess.run(cc, cwd=product, check=True)
    inputs[inputs.index(unit)] = str(cc[-1])
    # In this pinned musl tree only default_attr.c consumes DEFAULT_STACK_SIZE.
    attr = src.parent.parent / 'src/thread/default_attr.c'
    if hashlib.sha256(attr.read_bytes()).hexdigest() != '99be8ab4db8a5ca9278af138db6b3bb7132170c3715f82628acc1d772e3d2680':
        raise ValueError('unexpected stack initializer')
    config = here.parents[2] / 'overlay/vendor/google/panther/config.json'
    stack = json.loads(config.read_text())['device_stack_size']
    if stack != 1048576:
        raise ValueError('unvalidated product stack')
    unit, = [item for item in inputs if item.endswith('/soft_musl_src_shared_sp/default_attr.o')]
    args, = [shlex.split(c) for c in commands if c.endswith(' -o '+unit)]
    args[args.index('-MF')+1] = out/'default_attr.d'
    args[-1] = out/'default_attr.o'
    args.insert(args.index('-c'), f'-DTARGET_STACK_SIZE={stack}')
    subprocess.run(args, cwd=product, check=True)
    inputs[inputs.index(unit)] = str(args[-1])
    link = shlex.split(commands[-1])
    link[0] = sys.executable
    for i, arg in enumerate(link):
        link[i] = arg.replace('./lib.unstripped/'+target, str(out/'unstripped.so')).replace(
            target, str(out/leaf))
    link = [arg for arg in link if not arg.startswith('-Wl,--thinlto-cache')]
    with (product/'toolchain.ninja').open() as rules:
        for line in rules:
            if line.strip() == 'rule solink':
                break
        response = next(line for line in rules if line.startswith('  rspfile_content = ')).split(' = ',1)[1]
    response = response.replace('${in}', ' '.join(inputs))
    for key in ('libs', 'solibs'):
        marker = '  '+key+' = '
        response = response.replace('${'+key+'}', spec.split(marker,1)[1].splitlines()[0] if marker in spec else '')
    (out/(leaf+'.rsp')).write_text(response)
    subprocess.run(link, cwd=product, check=True)
    lib = out/leaf
    print(hashlib.sha256(lib.read_bytes()).hexdigest(), lib)


build('gles', product/'obj/third_party/musl/intermidiates/linux/musl_src_ported/ldso/dynlink.c',
      'obj/third_party/musl/usr/lib/aarch64-linux-ohos/sp/libc.so',
      'obj/third_party/musl/soft_libc_musl_shared_sp.ninja', 'soft_musl_ldso_shared_sp',
      '720c263698deed832b7ceafbd6cce8bece41bfbcb052aefbc794aab5d69423d3',
      '01d5dbea23db987568a4d921b2863876d06a582ae6c20c78c51366834379c9e5')
