"""Compare two isolated SurfaceBufferImpl builds against the linear01 device libraries."""
import argparse
import hashlib
from pathlib import Path
import re
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
SOURCE_HASH = 'b37c24d1e1c7d98e62b79f64d981be51755e856cc8bfcf83760b1435845bd230'
VENDOR_HASH = '0193c23ebdbf3c972fd0519a0d3fab214232b80377444c8f20af3f3dc8ee2022'
LIBS = ['libhilog.so', 'platformsdk/libipc_single.z.so'] + [
    'chipset-sdk-sp/' + name for name in (
        'libbuffer_handle.z.so', 'libutils.z.so', 'libsurface.z.so', 'libbegetutil.z.so',
        'libsec_shared.z.so', 'libdisplay_buffer_hdi_impl_v1_4.z.so', 'libhitrace_meter.so')]


def verify(log):
    old = 'format=12 reserve=0/0 read=40602000'
    pair = [old, 'format=34 reserve=0/0 read=40602000', old, 'format=34 reserve=1/1 read=0',
            'parcel keys=5 mixed-list=ok erase=ok rewrite=ok owner-released=ok']
    if log.splitlines() != pair * 3:
        raise ValueError('expected three complete control/candidate comparisons')


def build(args, libs):
    product = args.source / 'out/panther'
    src = Path('surface/src/surface_buffer_impl.cpp')
    control = args.source / 'foundation/graphic/graphic_surface' / src
    if hashlib.sha256(control.read_bytes()).hexdigest() != SOURCE_HASH:
        raise ValueError('need linear01 source with patch 0031 and without 0079')
    candidate = args.out / src
    candidate.parent.mkdir(parents=True)
    shutil.copyfile(control, candidate)
    patch = HERE.parents[2] / 'patches/0079-panther-hdr-metadata.patch'
    subprocess.run(['patch', '-p1', '-F0', '-f', '-i', patch], cwd=args.out, check=True)
    spec = (product / 'obj/foundation/graphic/graphic_surface/surface/surface_static.ninja').read_text()
    flags = [flag for key in ('defines', 'include_dirs')
             for flag in shlex.split(spec.split(key + ' = ', 1)[1].splitlines()[0])]
    if not all(f.startswith(('-I', '-D')) for f in flags):
        raise ValueError('unexpected product flags')
    headers = args.runtime / 'prebuilts/clang/ohos/linux-x86_64/llvm/include'
    system = args.runtime / 'out/panther/packages/phone/system/lib64'
    for label, source in [('control', control), ('candidate', candidate)]:
        subprocess.run([
            args.sdk / 'llvm/bin/clang++', '--target=aarch64-linux-ohos', '--sysroot=' + str(args.sdk / 'sysroot'),
            '-std=c++17', '-nostdinc++', '-nostdlib++', '-isystem', headers / 'libcxx-ohos/include/c++/v1',
            '-isystem', headers / 'c++/v1', '-fPIC', '-O2', '-fno-rtti', '-fno-exceptions', '-fvisibility=hidden',
            '-fvisibility-inlines-hidden', '-include../../build/config/compiler/force_include_cstdint.h',
            *flags, '-Wno-c++11-narrowing', '-DEXPECT_SHARED=' + str(int(label == 'candidate')), source,
            HERE / 'metadata_parcel.cpp', '-o', args.out / label, *libs, system / 'chipset-sdk-sp/libc++.so',
            system / 'libc.so'], cwd=product, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial')
    for name in ('source', 'runtime', 'out'):
        parser.add_argument(name, type=lambda v: Path(v).resolve())
    parser.add_argument('--sdk', type=Path, default=Path.home() / 'Library/OpenHarmony/Sdk/23/native')
    args = parser.parse_args()
    args.sdk = args.sdk.resolve()

    def hdc(*cmd):
        return subprocess.check_output(['hdc', '-t', args.serial, *cmd], text=True, timeout=60).strip()

    def shell(cmd):
        return hdc('shell', cmd)

    if shell('param get ohos.boot.hardware') != 'panther' or not shell(
            'sha256sum /vendor/lib64/passthrough/libdisplay_buffer_vendor.z.so').startswith(VENDOR_HASH + ' '):
        raise ValueError('expected linear01 on panther')
    args.out.mkdir()
    libs = []
    for lib in LIBS:
        dest = args.out / Path(lib).name
        hdc('file', 'recv', '/system/lib64/' + lib, str(dest))
        libs.append(dest)
    build(args, libs)
    remote = shell('umask 077; mktemp -d /data/local/tmp/hdrparcel.XXXXXXXX')
    if not re.fullmatch(r'/data/local/tmp/hdrparcel\.[a-zA-Z0-9]{8}', remote):
        raise ValueError(remote)
    try:
        for label in ('control', 'candidate'):
            binary = args.out / label
            dest = remote + '/' + label
            hdc('file', 'send', str(binary), dest)
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            if not shell('sha256sum ' + dest).startswith(digest + ' '):
                raise ValueError('upload mismatch')
            print(label, digest)
        log = shell(f'cd {remote} && chmod 700 control candidate && '
                    'for i in 1 2 3; do ./control && ./candidate || exit 1; done')
        (args.out / 'parcel.log').write_text(log + '\n')
        print(log)
        verify(log)
    finally:
        result = shell(f'unlink {remote}/control; unlink {remote}/candidate; rmdir {remote} && echo cleaned')
        if 'cleaned' not in result.splitlines():
            raise RuntimeError('check temporary files at ' + remote)


if __name__ == '__main__':
    main()
