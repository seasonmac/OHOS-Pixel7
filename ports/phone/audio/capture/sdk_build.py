"""Cross-build a standalone capture candidate from a local OHOS dependency tree."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess

from build import prepare


def build(root, out, sdk):
    root, out, sdk = (p.resolve() for p in (root, out, sdk))
    audio = root/'drivers/peripheral/audio'
    product = root/'out/panther'
    spec = (product/'obj/drivers/peripheral/audio/hdi_service/supportlibs/audio_capture_adapter.ninja').read_text()
    defines, includes = (shlex.split(line)[2:] for line in spec.splitlines()[:2])
    if not defines or not includes or any(not x.startswith('-D') for x in defines) or any(
            not x.startswith('-I') for x in includes):
        raise ValueError('unexpected GN settings')
    includes = [x.replace('adm_adapter/include','alsa_adapter/include') for x in includes
                if not x.startswith('-Iobj/third_party/musl/')]
    args = [sdk/'llvm/bin/clang', '--target=aarch64-linux-ohos', '--sysroot='+str(sdk/'sysroot'),
            '-fPIC', '-O2', '-fstack-protector-strong', '-I../../third_party/alsa-lib/include',
            '-I../../third_party/cJSON', *defines, *includes]
    out.mkdir(parents=True)
    prepare(audio/'supportlibs/alsa_adapter/src', out)
    objs = []
    for src in [out/'alsa_snd_capture.c', out/'alsa_lib_capture.c', out/'alsa_soundcard.c',
                audio/'hdi_service/primary_impl/src/audio_common.c']:
        obj = out/(src.stem+'.o')
        subprocess.run([*args, '-c', src, '-o', obj], cwd=product, check=True)
        objs.append(obj)
    deps = spec.split(': solink ',1)[1].splitlines()[0].split(' |')[0].split()
    libs = [p for p in deps if p.endswith('.so') and not p.startswith('obj/')]
    libs.extend(['thirdparty/alsa-lib/libasound.so','thirdparty/cJSON/libcjson.z.so'])
    lib = 'libaudio_capture_adapter.z.so'
    subprocess.run([*args, '-shared', '-Wl,--as-needed,-z,defs,-z,now,-z,relro,-soname,'+lib, '-o', out/lib,
                    *objs, *libs], cwd=product, check=True)
    print(out/lib)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    opts = parser.parse_args()
    build(opts.root, opts.out, opts.sdk)
