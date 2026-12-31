"""Link the private VM probe against platform Ark and platform libc++."""
from pathlib import Path
import shlex
import subprocess
import sys

from sdk_build import checked
from relink import MUSL, RUNTIME


def build(tree, dest, sdk):
    product = tree/'out/panther'
    obj = product/'obj/arkcompiler/toolchain/tooling'
    spec = checked(obj/'dynamic/libark_ecma_debugger_set.ninja',
        'df270cbcc2462c0a1bd01407c4cdc7acec56d3106d33a5a6a05af8f7af42c600').decode()
    flags = [f for line in spec.splitlines()[:4] for f in shlex.split(line)[2:]]
    src = Path(__file__).resolve().with_name('inspector_probe.cpp')
    subprocess.run([sdk/'llvm/bin/clang++',*flags,
                    '-nostdinc++','-isystem',RUNTIME+'../include/libcxx-ohos/include/c++/v1',
                    '-c',src,'-o',dest/'probe.o'], cwd=product,check=True)
    subprocess.run([sdk/'llvm/bin/clang++','--target=aarch64-linux-ohos','--sysroot='+str(sdk/'sysroot'),
                    dest/'probe.o',MUSL+'libc.so','-nostdlib++','-L'+RUNTIME+'aarch64-linux-ohos','-lc++',
                    'arkcompiler/toolchain/libark_tooling.so','arkcompiler/ets_runtime/libark_jsruntime.so',
                    '-Wl,--allow-shlib-undefined','-o',dest/'probe'], cwd=product,check=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path.home()/'Library/OpenHarmony/Sdk/23/native')
