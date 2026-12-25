"""Build the isolated FCodec and its system-ABI test client from a local product tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1] / 'ports/phone'
F = Path('foundation/multimedia/av_codec/services/engine/codec/video/fcodec')


def build(root, out, sdk):
    product = root / 'out/panther'
    spec = (product / 'obj' / F / 'fcodec.ninja').read_text()

    def flags(key, prefix):
        values = shlex.split(spec.split(key + ' = ', 1)[1].splitlines()[0])
        if not values or any(not item.startswith(prefix) for item in values):
            raise ValueError(key)
        return values

    out.mkdir(parents=True)
    for name, (src, before, after) in json.loads((PORT / 'sources.json').read_text()).items():
        if not name.startswith('fcodec/'):
            continue
        dst = out / Path(name).name
        if hashlib.sha256((root / src).read_bytes()).hexdigest() != before:
            raise ValueError(src)
        subprocess.run(['patch', '-s', '-f', '-F0', '-o', dst, root / src, PORT / (name+'.patch')], check=True)
        if hashlib.sha256(dst.read_bytes()).hexdigest() != after:
            raise ValueError(name)

    headers = root / 'prebuilts/clang/ohos/linux-x86_64/llvm/include'
    compiler = [sdk / 'llvm/bin/clang++', '--target=aarch64-linux-ohos', '--sysroot='+str(sdk/'sysroot'),
                '-std=c++17', '-nostdinc++', '-nostdlib++', '-isystem', headers/'libcxx-ohos/include/c++/v1',
                '-isystem', headers/'c++/v1', '-fPIC', '-O2', '-fno-rtti', '-fno-exceptions', '-DSA30_REPLAY',
                '-I'+str(out), '-I'+str(PORT/'fcodec'),
                '-I../../foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include',
                *flags('defines', '-D'), *[i for i in flags('include_dirs', '-I') if 'musl/' not in i]]
    deps = spec.split(': solink ', 1)[1].splitlines()[0].split(' |')[0].split()
    libs = [p for p in deps if p.endswith(('.a', '.so')) and 'musl/' not in p and not p.startswith('-')]
    system = product / 'packages/phone/system/lib64'
    libs.extend(['systemabilitymgr/samgr/libsamgr_proxy.z.so', system/'chipset-sdk-sp/libc++.so',
                 system/'libc.so', system/'chipset-sdk-sp/libclang_rt.ubsan_minimal.so'])
    sources = [out/'fcodec.cpp', out/'fcodec_capability_register.cpp', root/F/'fcodec_api.cpp']
    subprocess.run([*compiler, '-shared', '-Wl,--as-needed,-z,defs,-z,now,-z,relro,-soname,libfcodec.z.so',
                    '-o', out/'libfcodec.z.so', *sources, *libs], cwd=product, check=True)
    subprocess.run([*compiler, HERE/'fcodec_probe.cpp', '-o', out/'probe', '-Wl,--as-needed', *libs],
                   cwd=product, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.root.resolve(), args.out.resolve(), args.sdk.resolve())
