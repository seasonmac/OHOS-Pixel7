"""Build the isolated FCodec and its system-ABI test client from a local product tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1] / 'ports/phone'
F = Path('foundation/multimedia/av_codec/services/engine/codec/video/fcodec')


def build(root, out, sdk, selection=False):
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
        if before == after:
            shutil.copyfile(root / src, dst)
        else:
            subprocess.run(['patch', '-s', '-f', '-F0', '-o', dst, root / src, PORT / (name+'.patch')], check=True)
        if hashlib.sha256(dst.read_bytes()).hexdigest() != after:
            raise ValueError(name)

    headers = root / 'prebuilts/clang/ohos/linux-x86_64/llvm/include'
    # Some pared-down source trees have only the generic copy. Avoid two
    # libc++ stddef.h wrappers on the include_next path in a full tree.
    cxx = headers / 'libcxx-ohos/include/c++/v1'
    fallback = [] if (cxx / 'stddef.h').is_file() else ['-isystem', headers/'c++/v1']
    compiler = [sdk / 'llvm/bin/clang++', '--target=aarch64-linux-ohos', '--sysroot='+str(sdk/'sysroot'),
                '-std=c++17', '-nostdinc++', '-nostdlib++', '-isystem', cxx, *fallback,
                '-fPIC', '-O2', '-fno-rtti', '-fno-exceptions', '-DSA30_REPLAY',
                '-I'+str(out), '-I'+str(PORT/'fcodec'),
                '-I../../foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include',
                *flags('defines', '-D'), *[i for i in flags('include_dirs', '-I') if 'musl/' not in i]]
    deps = spec.split(': solink ', 1)[1].splitlines()[0].split(' |')[0].split()
    libs = [p for p in deps if p.endswith(('.a', '.so')) and 'musl/' not in p and not p.startswith('-')]
    system = product / 'packages/phone/system/lib64'
    libs.extend(['systemabilitymgr/samgr/libsamgr_proxy.z.so', system/'chipset-sdk-sp/libc++.so',
                 system/'libc.so', system/'chipset-sdk-sp/libclang_rt.ubsan_minimal.so'])
    # The system codec loader checks cross-DSO CFI type metadata on both exported entry points.
    cfi = ['-flto', '-fsanitize=cfi', '-fsanitize-cfi-cross-dso', '-fvisibility=default',
           '-fvisibility-inlines-hidden', '-fcfi-trap-function=__cfi_fail_report',
           '-fsanitize-blacklist=../../build/config/sanitizers/cfi_blocklist.txt',
           '-fsanitize-blacklist=../../build/config/sanitizers/cfi_blocklist_std.txt',
           '-Wl,--version-script=../../build/config/sanitizers/cfi.versionscript']
    sources = [out/'fcodec.cpp', out/'fcodec_capability_register.cpp', out/'fcodec_api.cpp']
    subprocess.run([*compiler, *cfi, '-shared', '-Wl,--as-needed,-z,defs,-z,now,-z,relro,-soname,libfcodec.z.so',
                    '-o', out/'libfcodec.z.so', *sources, *libs], cwd=product, check=True)
    subprocess.run([*compiler, *cfi, HERE/'fcodec_probe.cpp', '-o', out/'probe', '-Wl,--as-needed', *libs],
                   cwd=product, check=True)
    if selection:
        services = F.parents[3]
        video = Path('services/codec/server/video')
        obj = product / 'obj' / services
        parts = [obj/video/'av_codec_service/codec_factory.o',
                 obj/'engine/codeclist/libav_codec_engine_codeclist.a',
                 obj/'engine/codec/video/libav_codec_video_loader.a']
        subprocess.run([*compiler, *cfi, '-DCHECK_CODEC_SELECTION', '-I'+str(root/services/video),
                        '-I'+str(root/services/'engine/codeclist'), HERE/'fcodec_probe.cpp',
                        '-o', out/'selection', '-Wl,--as-needed', *parts, *libs], cwd=product, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--selection', action='store_true', help='Also link the product codec registry and factory')
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.root.resolve(), args.out.resolve(), args.sdk.resolve(), args.selection)
