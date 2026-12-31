"""Run from linear01 out/panther, with patches 0078 and 0079 beside this script."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
GRAPHIC = Path('obj/foundation/graphic')
NINJA = '../../prebuilts/build-tools/linux-x86/bin/ninja'
FENCE = '_ZN4OHOS9SyncFence13INVALID_FENCEE'
BASE = {
    'libsurface.z.so': 'edf40c1cf8d77d03cb867f55e8faa2e2a90ab99c967966d2ab6953cddbbdba8d',
    'libvulkan_swapchain.so': '793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def prepare(work, project, file, patch, sha):
    src = Path('../../foundation/graphic') / project / file
    check(digest(src) == sha, str(src))
    copy = work / file
    copy.parent.mkdir(parents=True)
    shutil.copyfile(src, copy)
    sp.run(['patch', '-p1', '-F0', '-f', '-i', HERE / patch], cwd=work, check=True)
    return src, copy


def rules(wd):
    toolchain = Path('toolchain.ninja').read_text()
    parts = re.findall(r'^rule (?:cxx|alink|solink)\n(?:  .*\n)+', toolchain, re.M)
    check(len(parts) == 3, 'unexpected toolchain')
    text = ''.join(parts).replace('${root_out_dir}/lib.unstripped/${output_dir}/', '${output_dir}/unstripped/')
    return f'pool build_toolchain_link_pool\n  depth = 1\nbuilddir = {wd}\n' + text


def build(wd, lib, src, static, link, fence=None):
    wd.mkdir(parents=True)
    cc = static.read_text()
    original = re.search(r'^build (\S+): cxx \S+/' + re.escape(src.name) + r' ', cc, re.M)[1]
    obj = wd / (src.stem + '.o')
    text = rules(wd) + cc.split('build ')[0] + f'build {obj}: cxx {src}\n'
    replacement = obj
    if fence:
        archive = re.search(r'^build (\S+): alink (.*)$', cc, re.M)
        inputs = archive[2].split(' |')[0].split()
        check(inputs.count(original) == 1, 'unexpected surface archive')
        inputs[inputs.index(original)] = str(obj)
        original = archive[1]
        replacement = wd / Path(original).name
        text += f'build {replacement}: alink {" ".join(inputs)}\n  arflags =\n'
    spec = link.read_text()
    line = next(s for s in spec.splitlines() if ': solink ' in s)
    path = line.split()[1]
    check(Path(path).name == lib and line.split().count(original) == 1, lib)
    inputs = line.split(': solink ')[1].split(' |')[0].split()
    inputs[inputs.index(original)] = str(replacement)
    if fence:
        inputs.insert(0, str(fence))
    flags = spec.split(line + '\n', 1)[1].split('\nbuild ')[0]
    flags = flags.replace('output_dir = ' + str(Path(path).parent), f'output_dir = {wd}')
    flags = flags.replace('thinlto-cache-dir=thinlto-cache', f'thinlto-cache-dir={wd}/cache')
    check(f'output_dir = {wd}\n' in flags and 'build ' not in flags, 'link flags')
    text += f'build {wd}/{lib} {wd}/unstripped/{lib}: solink {" ".join(inputs)}\n'
    text += '  target_output_name = ' + lib.split('.')[0] + '\n' + flags
    ninja = wd / 'build.ninja'
    ninja.write_text(text)
    sp.run([NINJA, '-f', ninja, '-j2', wd / lib], check=True)
    return wd / lib


def exports(file):
    lines = sp.check_output(['llvm-nm', '-D', '--defined-only', file], text=True).splitlines()
    return sorted(line.split(maxsplit=1)[1] for line in lines)


def main():
    work = Path(
        tempfile.mkdtemp(prefix='hdr.', dir='.')).resolve().relative_to(Path.cwd())
    print(work, flush=True)
    (work / 'python').symlink_to(shutil.which('python3'))
    os.environ.update(PATH=f'{work.resolve()}:{Path("../../prebuilts/clang/ohos/linux-x86_64/llvm/bin").resolve()}:' +
                      os.environ['PATH'], CCACHE_DISABLE='1', PYTHONDONTWRITEBYTECODE='1')
    fence = work / 'local.o'
    sp.run(['clang', '--target=aarch64-linux-ohos', '-x', 'assembler', '-c', '-', '-o', fence],
           input=f'.protected {FENCE}\n', text=True, check=True)
    surface = prepare(work, 'graphic_surface', 'surface/src/surface_buffer_impl.cpp',
                      '0079-panther-hdr-metadata.patch',
                      'b37c24d1e1c7d98e62b79f64d981be51755e856cc8bfcf83760b1435845bd230')
    swap = prepare(work, 'graphic_2d', 'frameworks/vulkan_layers/swapchain_layer/swapchain_layer.cpp',
                   '0078-vulkan-hlg-alias.patch',
                   '36d4900a63d26a95acad6a28a19c2fc5eff8c61a9c6c86528e953b03a4bff1ae')
    s = GRAPHIC / 'graphic_surface/surface'
    v = GRAPHIC / 'graphic_2d/frameworks/vulkan_layers/vulkan_swapchain_layer.ninja'
    for lib, sources, static, link, extra in [
        ('libsurface.z.so', surface, s/'surface_static.ninja', s/'surface.ninja', fence),
        ('libvulkan_swapchain.so', swap, v, v, None),
    ]:
        for label, src in zip(('control', 'candidate'), sources):
            result = build(work / label / lib.split('.')[0], lib, src, static, link, extra)
            print(digest(result), result, flush=True)
            if label == 'control':
                check(digest(result) == BASE[lib], 'control differs from linear01')
                baseline = exports(result)
            else:
                check(digest(result) != BASE[lib] and baseline and baseline == exports(result), 'exports or hash')
                if extra:
                    sym = sp.check_output(['llvm-readelf', '--dyn-syms', result], text=True)
                    reloc = sp.check_output(['llvm-readelf', '-r', result], text=True)
                    check(re.search(r'GLOBAL +PROTECTED +\d+ ' + FENCE + '$', sym, re.M) and FENCE not in reloc, FENCE)
                print('exports', len(baseline))
    print('verified', work)


if __name__ == '__main__':
    main()
