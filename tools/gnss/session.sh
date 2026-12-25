#!/bin/bash
# Run only with authorization for a temporary isolated receiver session.
set -euo pipefail
serial=${1:?USB serial}
d=${2:?private CP2A inputs}
seconds=${3:-10}
adapter=${GNSS_ADAPTER:-0}
diag=${GNSS_DIAG:-0}
[[ $diag == 0 || $diag == 1 ]] || { echo 'GNSS_DIAG must be 0 or 1' >&2; exit 2; }
[[ $adapter == 0 || $adapter == 1 ]] || { echo 'GNSS_ADAPTER must be 0 or 1' >&2; exit 2; }
[[ $seconds =~ ^([1-9]|[1-5][0-9]|60)$ ]] || { echo 'duration must be 1 to 60 seconds' >&2; exit 2; }
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
"$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin/aarch64-linux-android35-clang" \
    -std=c11 -Wall -Wextra -Werror -O2 -s -fPIC -shared -Wl,-z,defs \
    tools/gnss/session_events.c -llog -o "$d/session-events.so"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Wextra -Werror tools/gnss/private_session.c -o "$d/runner"
bash tools/gnss/build-offline-sensor.sh "$d" "${VENDOR_IMG:-out/p2-meta/images/vendor.img}" >"$d/build-sensor.log"
LC_ALL=C shasum -a256 "$d/offline-sensor.so" |grep "^a8eead2787f4b3db80e3145fb9d2d4d8957ec2d530463303b04b0e87acc9d694 "
if [[ $adapter == 1 ]]; then
    bash tools/gnss/build-adapter.sh "$d" isolated-test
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
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
if [[ $adapter == 1 ]]; then
    phone 'sha256sum /vendor/lib64/libgnss_interface_service_2.0.z.so' |grep '^6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d '
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gps.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/gps\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
hash=$(LC_ALL=C shasum -a256 "$d/gps.tar"|cut -d' ' -f1)
hdc -t "$serial" file send "$d/gps.tar" "$dir/gps.tar"
phone "sha256sum $dir/gps.tar"|grep "^$hash "
phone "export duration=$seconds adapter=$adapter diag=$diag; cd $dir && tar xf gps.tar && chmod 700 runner || exit 1; $(cat tools/gnss/session-control.sh)" |tee "$d/session.log"
for mark in ISOLATED STOPPED RESTORED; do grep -qx "$mark" "$d/session.log"; done
python3 tools/gnss/session_result.py "$d/session.log" --adapter "$adapter"
