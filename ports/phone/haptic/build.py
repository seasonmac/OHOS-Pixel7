"""Build Panther's single-vibrator VDI and extend the verified phone HDF table."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent


def configure(out):
    hc = out/'obj/drivers/interface/tools/hc-gen/bin/hc-gen'
    raw = (HERE/'hdf_default.hcb').read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'fa95d050f83a4858ca9a46e68ffaaefa43a29646869fd2d010c9ff7e8f244002':
        raise ValueError('unexpected HDF baseline')
    def run(*args):
        subprocess.run([hc, *args], cwd=HERE, check=True)
    run('-d', 'hdf_default.hcb')
    source = (HERE/'hdf_default.d.hcs').read_text().rstrip()
    source = source.replace("0xFFFFFFFFFFFFFFF8", "-8")
    (HERE/"hdf_default.d.hcs").write_text(source)
    if not source.endswith('    }\n}') or 'vibrator_host' in source:
        raise ValueError('unexpected host table')
    run('-o', 'roundtrip.hcb', 'hdf_default.d.hcs')
    if (HERE/'roundtrip.hcb').read_bytes() != raw:
        raise ValueError('HDF decompilation was lossy')
    (HERE/'extended.hcs').write_text(source[:-7] + (HERE/'host.hcs').read_text() + '    }\n}\n')
    run('extended.hcs')


def prepare_vdi(root, work, presets):
    src = (root/'drivers/peripheral/vibrator/hdi_impl/vibrator_interface_impl.cpp').read_text()
    prefix = src[:src.index('#include "vibrator_interface_impl.h"')]
    headers = src[src.index('#include <securec.h>'):src.index('constexpr int32_t')]
    factory = src[src.index('static int32_t CreateLightVdiInstance'):src.index('} // V1_1')]
    adapter = HERE/'panther.cpp'
    if presets:
        adapter = work/'preset-adapter.cpp'
        subprocess.run(['patch', '-F0', '-f', '-o', adapter, HERE/'panther.cpp', HERE/'presets.patch'], check=True)
    (work/'vdi.cpp').write_text(prefix + headers + adapter.read_text() + factory + '}\n')


def build(root, presets=False, control=None):
    root = root.resolve()
    os.chdir(root/'out/panther')
    work = HERE.relative_to(Path.cwd())
    configure(Path.cwd())
    (work/"lib.unstripped"/work).mkdir(parents=True, exist_ok=True)
    prepare_vdi(root, work, presets)
    source = work/'vdi.cpp'
    if control:
        # Retain the original debug source path without writing its build directory.
        original = Path(control)
        if original.name != 'vdi.cpp' or original.read_bytes() != source.read_bytes():
            raise ValueError('original adapter source differs')
        source = original
    base = Path('obj/drivers/peripheral/vibrator/hdi_impl/libhdi_vibrator_impl.ninja').read_text()
    rules = Path('toolchain.ninja').read_text()
    spec = f'builddir = {work}\n'
    for rule in ['cxx', 'solink']:
        section = rules.split('rule '+rule+'\n',1)[1].split('\nrule ',1)[0]
        spec += 'rule '+rule+'\n' + re.sub(r'  pool = .*\n', '', section+'\n').replace('/usr/bin/ccache ', '')
    spec += base.split('build obj/')[0]
    lib = 'libhdi_vibrator_impl.z.so'
    deps, flags = base.split(': solink ',1)[1].split('\n',1)
    deps = deps.split(' |')[0].split()[1:]
    spec += f'build {work}/vdi.o: cxx {source}\n  source_file_part = vdi.cpp\n  source_name_part = vdi\n'
    spec += f'build {work}/{lib}: solink {work}/vdi.o ' + ' '.join(deps) + '\n'
    spec += flags.replace('output_dir = hdf/drivers_peripheral_vibrator','output_dir = '+str(work)).replace(
        '-Wl,--thinlto-cache-dir=thinlto-cache', '-Wl,--thinlto-cache-dir='+str(work/'cache'))
    (work/'build.ninja').write_text(spec.replace('root_out_dir = .', 'root_out_dir = '+str(work)))
    os.environ['PATH'] = str(root/'prebuilts/python/linux-x86/current/bin')+':'+os.environ['PATH']
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja', '-f', work/'build.ninja', work/lib], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--presets', action='store_true')
    mode.add_argument('--control', help='Original vdi.cpp relative to out/panther')
    args = parser.parse_args()
    build(args.root, presets=args.presets, control=args.control)
