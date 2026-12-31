#!/bin/bash
set -euo pipefail
d=${1:?path containing stage}
python3 - "$d/stage" <<'PY'
import hashlib, sys
from pathlib import Path
d = Path(sys.argv[1])
lines = Path("tools/peripherals/cp2a.sha256").read_text().splitlines()
expected = {Path(p).name: h for h, source, p in map(str.split, lines)}
if len(expected) != 131 or len(lines) != len(expected):
    raise ValueError("unexpected CP2A inventory")
for name, digest in expected.items():
    path = d/name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
PY
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
host=${NDK_HOST_TAG:-darwin-x86_64}
"$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror -s tools/peripherals/load-private.c -ldl -o "$d/load-private"
bash tools/gnss/build-gps-table.sh "$d/gps-table"
cp tools/gnss/gps-table.sh "$d/"
python3 - "$d" <<'PY'
import hashlib,sys,tarfile
from pathlib import Path
d=Path(sys.argv[1])
files=[d/'stage'/Path(line.split()[2]).name for line in Path('tools/peripherals/cp2a.sha256').read_text().splitlines()]
files.extend([d/'load-private',d/'gps-table',d/'gps-table.sh'])
with tarfile.open(d/'runtime.tar','w',format=tarfile.USTAR_FORMAT) as archive:
    sums=[]
    for f in files:
        sums.append(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n')
        archive.add(f,arcname='stage/'+f.name)
    (d/'SHA256SUMS').write_text(''.join(sums))
    archive.add(d/'SHA256SUMS',arcname='stage/SHA256SUMS')
PY
