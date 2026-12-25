#!/bin/bash
set -euo pipefail
export LC_ALL=C
d=${1:?private CP2A directory}
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
bin="$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin"
"$bin/aarch64-linux-android35-clang" -std=c11 -Wall -Wextra -Werror -O2 -fPIC -shared -s \
    -Wl,-z,defs,-soname,libsitril-client.so "$(dirname "$0")/offline_ril.c" -o "$d/offline-ril.so"
python3 -B - "$d" "$bin/llvm-readelf" <<'PYTHON'
import hashlib
from pathlib import Path
import subprocess
import sys

d = Path(sys.argv[1])
helper = d / 'stage/libsitril-gps.so'
vendor = d / 'libsitril-client.so'
candidate = d / 'offline-ril.so'
for lib, sha in [(helper, 'c3d89a9242f7e00695be7e6861f251b6d351e2793d3bf45d258cad59239d86d5'),
                 (vendor, '6449958788f18ac8c17a472d15c493f2ed8a68fe14e39221e9e9eb436b8e33d7')]:
    if hashlib.sha256(lib.read_bytes()).hexdigest() != sha:
        sys.exit('unexpected CP2A library ' + lib.name)

def symbols(lib):
    data = subprocess.check_output([sys.argv[2], '-Ws', lib], text=True)
    return {row.split()[7] for row in data.splitlines() if 'FUNC' in row and
            'GLOBAL' in row and 'UND' not in row}

names = {s for s in symbols(vendor) if s.startswith('RILC_')}
raw = helper.read_bytes()
if len(names) != 7 or symbols(candidate) != names or not all(
        s.encode() + b'\0' in raw for s in names):
    sys.exit('RILC symbol mismatch')
for suffix in ('4OpenEPKc', '4SendEPvjS0_mPFvjiS0_mjEj',
               '34RegisterUnsolicitedResponseHandlerEPvPFvjS0_mjE',
               '19SetIndicationFilterEPvPim'):
    if '_ZN21RilClientHelperDLImpl' + suffix not in symbols(helper):
        sys.exit('RILC helper signature mismatch')
if raw[0x1625:0x162c] != b'GpsApi\0':
    sys.exit('unexpected GPS client name')
print('CP2A GPS RIL helper ABI and seven client exports checked')
PYTHON
shasum -a256 "$d/offline-ril.so"
