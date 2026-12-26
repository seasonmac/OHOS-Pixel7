#!/bin/bash
# Temporarily restart only the registered GNSS host. Default is config only.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?broker package directory}
mode=${3:-check}
[[ $mode == check || $mode == twice || $mode == interval || $mode == caps || $mode == expiry ]]
src=tools/gnss/hdi
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
pkg=$out/vendor/bin/panther_gnss
libs=$out/vendor/lib64
bin=$out/system-test
phone() { hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
python3 -B - "$out" "$mode" <<'PY'
from tools.gnss.hdi import broker_image as b
from pathlib import Path
import sys
package = Path(sys.argv[1])
if sys.argv[2] == 'expiry':
    # The shortened timer is valid only here, never in a managed image.
    manifest = package/b.DIR[1:]/'SHA256SUMS'
    test_sha = b.image.digest(manifest)
    b.require(test_sha in {
        '08d58f2e46b8afce63d0667791a15d8a667ecb24ca73f6665c0f9297930801fe',  # broker11
        '1aae8b984d532fc59f7d737cdfa5381714b52bf5a35b803c453113ebf37765bf',  # broker12
    }, 'pinned 8s expiry test package required')
    hashes, _ = b.parse_manifest(manifest, test_sha, b.INTERVAL_SERVICE)
else:
    hashes, _ = b.expected(package)
b.require(hashes.get(b.SERVICE) in (b.PATCHED_SERVICE, b.INTERVAL_SERVICE), 'patched package required')
if sys.argv[2] == 'interval':
    b.require(hashes.get(b.SERVICE) == b.INTERVAL_SERVICE, 'interval-aware package required')
for name, sha in hashes.items():
    p = package/name[1:]
    b.require(not p.is_symlink() and p.is_file() and b.image.digest(p) == sha, 'bad input '+name)
PY
GNSS_SESSION_TEST=1 bash "$src/build.sh" "$bin"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -O2 -Wall -Wextra -Werror \
    "$src/arm.c" -o "$bin/arm"
files=("$pkg/receiver" "$pkg/SHA256SUMS" "$pkg/session-control.sh" "$pkg/gps.tar" "$pkg/broker"
       "$libs/vendorGnssAdapter.so" "$libs/libgnss_interface_service_2.0.z.so"
       "$src/trial-device.sh" "$bin/gnss-hdi" "$bin/arm")
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnsstrial.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnsstrial\.[a-zA-Z0-9]{8}$ ]]
echo "trial_dir=$dir"
cleanup() {
    phone "cd $dir && test ! -e running && rm -f receiver SHA256SUMS session-control.sh gps.tar broker vendorGnssAdapter.so libgnss_interface_service_2.0.z.so trial-device.sh gnss-hdi arm broker.log && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN
}
trap cleanup EXIT
for file in "${files[@]}"; do
    name=${file##*/}
    hash=$(shasum -a256 "$file"|cut -d' ' -f1)
    hdc -t "$serial" file send "$file" "$dir/$name"
    phone "sha256sum $dir/$name" |grep -Fqx "$hash  $dir/$name"
done
log=$bin/$mode.log
if [[ $mode == caps ]]; then
    phone "set -eu
cd $dir
chmod 644 *.so
chmod 700 broker receiver arm
./arm legacy-check || echo legacy_failed=1
./arm managed-check && echo managed_passed=1" |tee "$log"
    grep -Fxq legacy_failed=1 "$log"
    grep -Fxq wake_writable=0 "$log"
    grep -Fxq managed_passed=1 "$log"
    grep -Eq '^CapEff:[[:space:]]+0000001000200002$' "$log"
    exit 0
fi
phone "set -eu
cd $dir
chmod 644 *.so
chmod 700 broker receiver arm gnss-hdi
rc=0
./arm pin \$(pidof location_host) $mode || rc=\$?
echo trial_exit=\$rc" |tee "$log"
for line in 'candidate_mapped=1' 'system_trial=1' 'system_restored=1' 'trial_exit=0' 'binder_config=0 disable=0'; do
    grep -Fxq "$line" "$log"
done
if [[ $mode == twice || $mode == interval || $mode == expiry ]]; then
    test "$(grep -c '^system_round=' "$log")" = 2
    test "$(grep -c '^unexpected_callback_uid=0$' "$log")" = 2
    test "$(grep -cx RESTORED "$log")" = 2
fi
if [[ $mode == interval ]]; then
    test "$(grep '^receiver_interval_ms=' "$log")" = $'receiver_interval_ms=2000\nreceiver_interval_ms=1000'
fi
if [[ $mode == expiry ]]; then
    grep -Eq '^before_stop_seconds=15 statuses=30 reports=[1-9][0-9]*$' "$log"
    grep -Eq '^before_stop_seconds=4 statuses=10 reports=[1-9][0-9]*$' "$log"
    test "$(grep -cx client_exit=0 "$log")" = 2
    test "$(grep -cx STOPPED "$log")" = 2
fi
