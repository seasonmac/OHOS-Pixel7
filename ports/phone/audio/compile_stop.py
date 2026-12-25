"""Rebuild and verify the panther audio client from a trusted product tree using SDK 23."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shlex
import subprocess

SERVICE = 'foundation/multimedia/audio_framework/services/audio_service'
SOURCE = Path(SERVICE)/'client/src/renderer_in_client_public.cpp'
BASE = '342a0f4006d08190ccf3816cd187591fb5bd89cead743da5d5bd7ab8f896431c'


LIB = 'libaudio_stream_client.z.so'
RUNTIME = '../../prebuilts/clang/ohos/linux-x86_64/llvm/lib/'
CRT = RUNTIME+'clang/15.0.4/lib/aarch64-linux-ohos/'
MUSL = 'obj/third_party/musl/usr/lib/aarch64-linux-ohos/'


def link_client(product, dest, sdk, spec, source):
    def args(key):
        return shlex.split(spec.split(key+' = ',1)[1].splitlines()[0])
    baseline = product/'multimedia/audio_framework'/LIB
    if hashlib.sha256(baseline.read_bytes()).hexdigest() != '302a9f69ce5361ed3fdae1801ee78857746c3fe35d0ec8bdd9da9f69395737bd':
        raise ValueError('unexpected audio client')
    inputs = spec.split(': solink ')[1].split(' |')[0].split()
    unit, = [item for item in inputs if item.endswith('/renderer_in_client_public.o')]
    flags = [f for f in args('  ldflags') if not f.startswith('-Wl,--thinlto-cache')]
    clang = sdk/'llvm/bin/clang++'
    headers = RUNTIME+'../include/libcxx-ohos/include/c++/v1'
    if '#define _LIBCPP_ABI_NAMESPACE __h' not in (product/headers/'__config_site').read_text():
        raise ValueError('requires platform libc++ headers')
    for name in ('control','rebuilt','guarded'):
        items = inputs.copy()
        if name != 'control':
            cc = [*args('defines'), *args('include_dirs'), *args('cflags'), *args('cflags_cc')]
            cc.extend(['-nostdinc++', '-isystem', headers])
            if name == 'guarded':
                cc.append('-ffile-prefix-map='+str(dest)+'=../..')
            obj = dest/(name+'.o')
            src = source if name == 'guarded' else Path('../..')/SOURCE
            subprocess.run([clang, *cc, '-c',src,'-o',obj],
                           cwd=product,check=True)
            items[items.index(unit)] = obj
        out = dest/name
        out.mkdir()
        subprocess.run([clang,'-shared',*flags,'-L'+RUNTIME+'aarch64-linux-ohos','-o',out/LIB,
                        '-Wl,--whole-archive',*items,*args('  solibs'),'-Wl,--no-whole-archive',
                        MUSL+'crti.o',CRT+'clang_rt.crtbegin.o',*args('  libs'), MUSL+'crtn.o',
                        CRT+'clang_rt.crtend.o','-Wl,-soname='+LIB], cwd=product, check=True)
        print(name, hashlib.sha256((out/LIB).read_bytes()).hexdigest())


def build(root, dest, sdk):
    root, dest, sdk = (p.resolve() for p in (root, dest, sdk))
    product = root/'out/panther'
    spec = (product/'obj'/SERVICE/'audio_stream_client.ninja').read_text()
    if hashlib.sha256(spec.encode()).hexdigest() != 'd61e8a3b2ce5d7091080e8772eb3fe05b8d34240c08ad52f5212def8fa192300':
        raise ValueError('unexpected GN target')
    src = (root/SOURCE).read_bytes()
    if hashlib.sha256(src).hexdigest() != BASE:
        raise ValueError('unexpected client baseline')
    dest.mkdir()
    candidate = dest/SOURCE
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(src)
    subprocess.run(['patch','-p1','-F0'], input=(Path(__file__).resolve().parents[3]/'patches/0080-audio-paused-stop.patch').read_bytes(),
                   cwd=dest/'foundation/multimedia/audio_framework', check=True)
    link_client(product, dest, sdk, spec, candidate)
    verify(product, dest, sdk)


def verify(product, dest, sdk):
    tools = sdk/'llvm/bin'
    def signature(lib):
        dyn = subprocess.check_output([tools/'llvm-readelf','-d',lib], text=True)
        needed = re.findall(r'\((?:SONAME|NEEDED)\).*?\[(.*?)\]', dyn)
        symbols = subprocess.check_output([tools/'llvm-nm','-D','-P',lib], text=True)
        types = sorted(tuple(line.split()[:2]) for line in symbols.splitlines())
        if LIB not in needed or not types:
            raise ValueError('missing dynamic metadata')
        return needed, types

    def code(lib):
        # Use a separate output, never rewrite any input in the product tree.
        subprocess.run([tools/'llvm-objcopy','--dump-section','.text='+str(dest/'text.bin'),
                        lib,dest/'scratch.elf'], check=True)
        return hashlib.sha256((dest/'text.bin').read_bytes()).hexdigest()

    baseline = product/'multimedia/audio_framework'/LIB
    expected = signature(baseline)
    original = code(baseline)
    for name in ('control','rebuilt','guarded'):
        lib = dest/name/LIB
        if signature(lib) != expected or (code(lib) == original) != (name != 'guarded'):
            raise ValueError('unexpected code or dynamic interface: '+name)
    output = dest/LIB
    subprocess.run([tools/'llvm-strip','-o',output,dest/'guarded'/LIB],check=True)
    if signature(output) != expected or code(output) != code(dest/'guarded'/LIB):
        raise ValueError('stripped image mismatch')
    print('verified', len(expected[1]), hashlib.sha256(output.read_bytes()).hexdigest())
    (dest/'scratch.elf').unlink()
    (dest/'text.bin').unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tree', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.tree, args.dest, args.sdk)
