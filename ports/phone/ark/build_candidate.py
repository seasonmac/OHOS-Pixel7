"""Recompile one debugger unit and relink outside the existing panther products."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(patch):
    # Run from the OHOS source root. Do not include the main Ninja graph.
    out = Path('out/panther')
    src = Path('arkcompiler/toolchain/tooling/dynamic/debugger_service.cpp')
    lib = 'arkcompiler/toolchain/libark_tooling.so'
    if digest(src) != '4525fa1718ab5054ab62cd5a3cfde38bcd6361d761d0ce43a6e86971ee08c258':
        raise ValueError('unexpected toolchain source')
    if digest(out/lib) != 'dfb159fc70e077f2caf4188a1777fec0a41a47fd293924da614fa85936317202':
        raise ValueError('unexpected link baseline')
    dest = Path(tempfile.mkdtemp(prefix='ark-candidate-', dir=out)).resolve()
    print(dest, flush=True)
    unit = dest/src
    unit.parent.mkdir(parents=True)
    unit.write_bytes(src.read_bytes())
    subprocess.run(['patch','-F0','-p1'],cwd=dest,input=patch,check=True)
    obj = out/'obj/arkcompiler/toolchain/tooling'
    compile_ninja = (obj/'dynamic/libark_ecma_debugger_set.ninja').read_text()
    link_ninja = (obj/'libark_ecma_debugger.ninja').read_text()
    rules = (out/'toolchain.ninja').read_text()
    lines = ['builddir = '+dest.name]
    for name in ('cxx','solink'):
        rule, = re.findall('^rule '+name+r'\n(?:  .*\n)+',rules,re.M)
        lines.append(rule.replace('/usr/bin/ccache ', '').replace('  pool = build_toolchain_link_pool\n',''))
    objname, = re.findall(r'^build (\S+/debugger_service.o): cxx ',compile_ninja,re.M)
    prefix = compile_ninja.split('\nbuild ')[0]
    compile_lines = [prefix, 'include_dirs = $include_dirs -I../../'+str(src.parent),
              f'build {dest.name}/debugger_service.o: cxx {dest.name}/{src}']
    head = link_ninja.split('\nbuild ')[0]
    edge, = re.findall(r'^build arkcompiler/toolchain/libark_tooling.so .*\n(?:  .*\n)+',link_ninja,re.M)
    if edge.count(objname) != 1:
        raise ValueError('missing object input')
    edge = re.sub(r' \|\| .*', '',edge)
    edge = edge.replace(objname, dest.name+'/debugger_service.o')
    edge = edge.replace('arkcompiler/toolchain/libark_tooling.so', dest.name+'/libark_tooling.so', 1)
    edge = edge.replace('./lib.unstripped/arkcompiler/toolchain/', dest.name+'/lib.unstripped/'+dest.name+'/')
    edge = edge.replace('  output_dir = arkcompiler/toolchain','  output_dir = '+dest.name)
    edge = edge.replace('--thinlto-cache-dir=thinlto-cache','--thinlto-cache-dir='+dest.name+'/cache')
    # Ninja resolves rule variables lazily. Keep each GN target in its own scope.
    for name, body in [('compile', compile_lines), ('link', [head, 'root_out_dir = '+dest.name, edge])]:
        child = dest/(name+'.ninja')
        child.write_text('\n'.join(body)+'\n')
        lines.append('subninja '+str(child.relative_to(out.resolve())))
    manifest = dest/'candidate.ninja'
    manifest.write_text('\n'.join(lines)+'\n')
    cmd = ['../../prebuilts/build-tools/linux-x86/bin/ninja','-f',str(manifest)]
    subprocess.run(cmd, cwd=out, check=True)
    print('candidate',digest(dest/'libark_tooling.so'))


if __name__ == '__main__':
    build(Path(__file__).with_name('dispatch.patch').read_bytes())
