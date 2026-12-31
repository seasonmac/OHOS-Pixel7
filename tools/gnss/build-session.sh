#!/bin/bash
# Local compilation and packaging only. Shared by temporary and installed entry points.
set -euo pipefail
d=${1:?private CP2A inputs}
adapter=${2:?adapter 0 or 1}
[[ $adapter == 0 || $adapter == 1 ]] || exit 2
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
"$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin/aarch64-linux-android35-clang" \
    -std=c11 -Wall -Wextra -Werror -O2 -s -fPIC -shared -Wl,-z,defs \
    tools/gnss/session_events.c -llog -o "$d/session-events.so"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Wextra -Werror tools/gnss/private_session.c -o "$d/runner"
bash tools/gnss/build-offline-sensor.sh "$d" "${VENDOR_IMG:-out/p2-meta/images/vendor.img}" >"$d/build-sensor.log"
LC_ALL=C shasum -a256 "$d/offline-sensor.so" |grep "^a8eead2787f4b3db80e3145fb9d2d4d8957ec2d530463303b04b0e87acc9d694 "
if [[ $adapter == 1 ]]; then
    bash tools/gnss/build-adapter.sh "$d" installed
else
    bash tools/gnss/build-gps-client.sh "$d/gps-client"
fi
bash tools/gnss/build-offline-ril.sh "$d" >"$d/build-ril.log"
LC_ALL=C shasum -a256 "$d/offline-ril.so" |grep "^a3761f92d14bfd6a1c8c31217306b17dad959ec8a6cf47f9487ce688141cea4b "
python3 - "$d" "$adapter" <<'PY'
import hashlib,sys,tarfile
from pathlib import Path
d = Path(sys.argv[1])
expected = {Path(p).name: h for h,src,p in map(str.split,Path('tools/peripherals/cp2a.sha256').read_text().splitlines())}
expected.update({
    'gps.xml':'b022931a5093e76a18e7b48e95a979531a801083272210c950f37971378604c4',
    'lhd.conf':'4c628dc6e160f8fd2aff4c44275a958cdc405a1f707ede95a6f71ca659ab82ae',
    'SensorHub.patch':'ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55',
    'lhd-wake.so':'afbe98cba0ca544db1f8a07fa4ee0fdc0ad23c93a4537f1b2c50c0435bd3dc75',
})
libs = """lhd gpsd gps.default.so libsitril-gps.so libsensorndkbridge.so
android.frameworks.sensorservice-V1-ndk.so android.hardware.sensors-V2-ndk.so
libssl.so libcrypto.so libandroid_net.so libunwindstack.so android.hardware.sensors-V3-ndk.so
android.hardware.common.fmq-V1-ndk.so libnetd_client.so libcom.android.tethering.connectivity_native.so liblzma.so""".split()
with tarfile.open(d/'gps.tar','w',format=tarfile.USTAR_FORMAT) as tar:
    for name in libs+['lhd.conf','gps.xml','SensorHub.patch','lhd-wake.so']:
        path = (d/'stage' if name in libs else d)/name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected[name]:
            raise ValueError(name)
        tar.add(path,arcname='libhardware_legacy.so' if name=='lhd-wake.so' else name)
    tar.add(d/'session-events.so',arcname='session-events.so')
    tar.add('tools/gnss/receiver.sh',arcname='receiver.sh')
    tar.add('tools/gnss/session-device.sh',arcname='session-device.sh')
    tar.add(d/'gps-client',arcname='gps-client')
    if sys.argv[2] == '1':
        for name in ('adapter-probe', 'vendorGnssAdapter.so'):
            if (d/name).is_symlink():
                raise ValueError(name)
            tar.add(d/name, arcname=name)
    tar.add(d/'offline-sensor.so',arcname='offline.so')
    tar.add(d/'offline-ril.so',arcname='libsitril-client.so')
    tar.add(d/'runner',arcname='runner')
PY
