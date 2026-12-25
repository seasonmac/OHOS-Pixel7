#!/bin/bash
set -euo pipefail
export LC_ALL=C
sdk=${ANDROID_HOME:-"$HOME/Library/Android/sdk"}
ndk=${ANDROID_NDK_HOME:-"$sdk/ndk/30.0.16248370"}
host=${NDK_HOST_TAG:-darwin-x86_64}
bin="$ndk/toolchains/llvm/prebuilt/$host/bin"
d=${1:?private CP2A directory}
api="$d/stage/android.frameworks.sensorservice-V1-ndk.so"
test "$(shasum -a256 "$api" | cut -d' ' -f1)" = bb64f2282cd76a088759d10a1851337f40c3a05095257191c93ab879a5fd1b22
img=${2:?OHOS vendor.img containing /panther/libc++.so}
debugfs=${DEBUGFS:-/usr/local/opt/e2fsprogs/sbin/debugfs}
tmp=$(mktemp -d)
trap 'rm -f "$tmp/libc++.so" "$tmp/offline-sensor.so"; rmdir "$tmp"' EXIT
"$debugfs" -R "dump /panther/libc++.so $tmp/libc++.so" "$img"
"$bin/aarch64-linux-android35-clang++" -std=c++17 -Wall -Wextra -Werror -O2 -fno-exceptions -fno-rtti \
    -isystem "$sdk/platforms/android-35/optional/libbinder_ndk_cpp" -fPIC -shared -nostdlib++ \
    -Wl,-z,defs "$(dirname "$0")/offline_sensor.cpp" "$api" "$tmp/libc++.so" -lbinder_ndk -ldl \
    -o "$tmp/offline-sensor.so"
# Check concrete manager and event queue slots against the corresponding CP2A AIDL
# default class. Both vtables begin with two ABI words and six base methods.
python3 -B - "$bin/llvm-readelf" "$api" "$tmp/offline-sensor.so" <<'PYTHON'
import subprocess
import sys

def methods(path, cls, count):
    name = "N4aidl7android10frameworks13sensorservice" + str(len(cls)) + cls
    elf = subprocess.check_output([sys.argv[1], "-Ws", "-Wr", path], text=True)
    base = int(next(row.split()[1] for row in elf.splitlines()
                    if "OBJECT" in row and row.endswith("_ZTV" + name + "E")), 16)
    slots = {}
    for row in elf.splitlines():
        fields = row.split()
        if len(fields) >= 5 and fields[2] == "R_AARCH64_ABS64":
            offset = int(fields[0], 16) - base
            if 64 <= offset < 64 + 8 * count and fields[4].startswith("_Z" + name):
                slots[offset] = fields[4][len("_Z" + name):]
    if sorted(slots) != list(range(64, 64 + 8 * count, 8)):
        sys.exit("incomplete AIDL vtable: " + cls)
    return slots

for api, impl, count in [("ISensorManager", "Offline", 5), ("IEventQueue", "OfflineQueue", 2)]:
    if methods(sys.argv[2], api + "Default", count) != methods(sys.argv[3], impl, count):
        sys.exit(api + " method ABI mismatch")
    print("CP2A " + api + " method ABI checked")
PYTHON
"$bin/llvm-strip" --strip-unneeded "$tmp/offline-sensor.so"
cp "$tmp/offline-sensor.so" "$d/offline-sensor.so"
shasum -a256 "$d/offline-sensor.so"
