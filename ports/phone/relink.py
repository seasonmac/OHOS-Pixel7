"""Relink a single C++ unit using pinned OHOS 7 GN inputs and the host SDK."""
import hashlib
import re
import shlex
import subprocess
from pathlib import Path


RUNTIME = '../../prebuilts/clang/ohos/linux-x86_64/llvm/lib/'
CRT = RUNTIME+'clang/15.0.4/lib/aarch64-linux-ohos/'
MUSL = 'obj/third_party/musl/usr/lib/aarch64-linux-ohos/'


def link_client(product, dest, sdk, spec, source, original, baseline, compile_spec=None):
    libname = baseline.name
    def cc_args(key):
        return shlex.split((compile_spec or spec).split(key+' = ',1)[1].splitlines()[0])

    def args(key):
        return shlex.split(spec.split(key+' = ',1)[1].splitlines()[0])
    inputs = spec.split(': solink ')[1].split(' |')[0].split()
    unit, = [item for item in inputs if item.endswith('/'+original.stem+'.o')]
    flags = [f for f in args('  ldflags') if not f.startswith('-Wl,--thinlto-cache')]
    clang = sdk/'llvm/bin/clang++'
    headers = RUNTIME+'../include/libcxx-ohos/include/c++/v1'
    if '#define _LIBCPP_ABI_NAMESPACE __h' not in (product/headers/'__config_site').read_text():
        raise ValueError('requires platform libc++ headers')
    for name in ('control','rebuilt','guarded'):
        items = inputs.copy()
        if name != 'control':
            cc = [*cc_args('defines'), *cc_args('include_dirs'), *cc_args('cflags'), *cc_args('cflags_cc')]
            cc.extend(['-nostdinc++', '-isystem', headers])
            if name == 'guarded':
                cc.append('-ffile-prefix-map='+str(dest)+'=../..')
            obj = dest/(name+'.o')
            src = source if name == 'guarded' else Path('../..')/original
            subprocess.run([clang, *cc, '-c',src,'-o',obj],
                           cwd=product,check=True)
            items[items.index(unit)] = obj
        out = dest/name
        out.mkdir()
        subprocess.run([clang,'-shared',*flags,'-L'+RUNTIME+'aarch64-linux-ohos','-o',out/libname,
                        '-Wl,--whole-archive',*items,*(args('  solibs') if '  solibs = ' in spec else []),'-Wl,--no-whole-archive',
                        MUSL+'crti.o',CRT+'clang_rt.crtbegin.o',*args('  libs'), MUSL+'crtn.o',
                        CRT+'clang_rt.crtend.o','-Wl,-soname='+libname], cwd=product, check=True)
        print(name, hashlib.sha256((out/libname).read_bytes()).hexdigest())


def verify(baseline, dest, sdk, *, added_lib=None, imports=()):
    libname = baseline.name
    tools = sdk/'llvm/bin'
    def signature(lib):
        dyn = subprocess.check_output([tools/'llvm-readelf','-d',lib], text=True)
        needed = re.findall(r'\((?:SONAME|NEEDED)\).*?\[(.*?)\]', dyn)
        symbols = subprocess.check_output([tools/'llvm-nm','-D','-P',lib], text=True)
        types = sorted(tuple(line.split()[:2]) for line in symbols.splitlines())
        if libname not in needed or not types:
            raise ValueError('missing dynamic metadata')
        return needed, types

    def code(lib):
        # Use a separate output, never rewrite any input in the product tree.
        subprocess.run([tools/'llvm-objcopy','--dump-section','.text='+str(dest/'text.bin'),
                        lib,dest/'scratch.elf'], check=True)
        return hashlib.sha256((dest/'text.bin').read_bytes()).hexdigest()

    expected = signature(baseline)
    needed, symbols = expected
    if added_lib:
        after, library = added_lib
        needed = needed.copy()
        needed.insert(needed.index(after)+1, library)
    guarded = needed, sorted(symbols+[(entry, 'U') for entry in imports])
    original = code(baseline)
    for name in ('control','rebuilt','guarded'):
        lib = dest/name/libname
        interface = guarded if name == 'guarded' else expected
        if signature(lib) != interface or (code(lib) == original) != (name != 'guarded'):
            raise ValueError('unexpected code or dynamic interface: '+name)
    output = dest/libname
    subprocess.run([tools/'llvm-strip','-o',output,dest/'guarded'/libname],check=True)
    if signature(output) != guarded or code(output) != code(dest/'guarded'/libname):
        raise ValueError('stripped image mismatch')
    print('verified', len(guarded[1]), hashlib.sha256(output.read_bytes()).hexdigest())
    (dest/'scratch.elf').unlink()
    (dest/'text.bin').unlink()
