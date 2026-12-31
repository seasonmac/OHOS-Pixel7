"""Build an isolated ARM64 haptic VDI and factory client with OHOS system C++ headers."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess

from build import HERE, prepare_vdi


def build(root, out, sdk, presets):
    product = root/'out/panther'
    ninja = product/'obj/drivers/peripheral/vibrator/hdi_impl/libhdi_vibrator_impl.ninja'
    spec = ninja.read_text()

    def flags(key, prefix):
        values = shlex.split(spec.split(key+' = ', 1)[1].splitlines()[0])
        if not values or any(not item.startswith(prefix) for item in values):
            raise ValueError(key)
        return values

    out.mkdir(parents=True)
    prepare_vdi(root, out, presets)
    headers = root/'prebuilts/clang/ohos/linux-x86_64/llvm/include'
    compiler = [sdk/'llvm/bin/clang++', '--target=aarch64-linux-ohos', '--sysroot='+str(sdk/'sysroot'),
                '-std=c++17', '-nostdinc++', '-nostdlib++', '-isystem', headers/'libcxx-ohos/include/c++/v1',
                '-isystem', headers/'c++/v1', '-fPIC', '-O2', '-fno-rtti', '-fno-exceptions',
                '-fvisibility-inlines-hidden', '-flto=thin', '-fsplit-lto-unit', '-Wl,--lto-O0,--gc-sections', '-I'+str(HERE),
                *flags('defines', '-D'), *[i for i in flags('include_dirs', '-I') if 'musl/' not in i]]
    system = product/'packages/phone/system/lib64'
    libs = ['hiviewdfx/hilog/libhilog.so', system/'libc.so', system/'chipset-sdk-sp/libc++.so']
    lib = 'libhdi_vibrator_impl.z.so'
    subprocess.run([*compiler, '-shared', '-Wl,--as-needed,-z,defs,-z,now,-z,relro,-soname,'+lib,
                    '-o', out/lib, out/'vdi.cpp', *libs], cwd=product, check=True)
    subprocess.run([*compiler, '-Wl,--as-needed', '-o', out/'probe', HERE/'probe.cpp', *libs],
                   cwd=product, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--presets', action='store_true')
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.root.resolve(), args.out.resolve(), args.sdk.resolve(), args.presets)
