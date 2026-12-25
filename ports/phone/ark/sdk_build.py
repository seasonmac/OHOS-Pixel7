"""Build the Ark dispatch candidate without editing the existing server tree."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from relink import link_client, verify


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('unexpected input '+str(path))
    return data


def verify_ark(baseline, dest, sdk):
    # Only these two platform imports may differ. Keep every export unchanged.
    verify(baseline, dest, sdk, added_lib=('libsec_shared.z.so','libffrt.so'),
           imports=('ffrt_this_task_get_id','getproctid'))


def build(tree, dest, sdk):
    product = tree/'out/panther'
    original = Path('arkcompiler/toolchain/tooling/dynamic/debugger_service.cpp')
    baseline = product/'arkcompiler/toolchain/libark_tooling.so'
    checked(baseline, 'dfb159fc70e077f2caf4188a1777fec0a41a47fd293924da614fa85936317202')
    obj = product/'obj/arkcompiler/toolchain/tooling'
    compile_spec = checked(obj/'dynamic/libark_ecma_debugger_set.ninja',
        'df270cbcc2462c0a1bd01407c4cdc7acec56d3106d33a5a6a05af8f7af42c600')
    spec = checked(obj/'libark_ecma_debugger.ninja',
        '89894994c1824e038cfae07baa2f5fad4ce74f464536f54687479e06b266af54')
    data = checked(tree/original, '4525fa1718ab5054ab62cd5a3cfde38bcd6361d761d0ce43a6e86971ee08c258')
    dest.mkdir()
    source = dest/original
    source.parent.mkdir(parents=True)
    source.write_bytes(data)
    subprocess.run(['patch','-F0','-p1'], input=Path(__file__).with_name('dispatch.patch').read_bytes(),
                   cwd=dest, check=True)
    link_client(product, dest, sdk, spec.decode(), source, original, baseline, compile_spec.decode())
    verify_ark(baseline, dest, sdk)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tree', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--sdk', type=Path, default=Path(os.environ.get('OHOS_NATIVE_HOME',
                        Path.home()/'Library/OpenHarmony/Sdk/23/native')))
    args = parser.parse_args()
    build(args.tree.resolve(), args.dest.resolve(), args.sdk.resolve())
