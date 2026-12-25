#!/bin/bash
# Validate a candidate against the running vendor without starting a receiver.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?receiver package root}
live=0
case "${3:-}" in
    "") ;;
    --session) live=1 ;;
    *) exit 2 ;;
esac
export GNSS_SESSION_TEST=$live
pkg="$out/vendor/bin/panther_gnss"
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
cmp "$pkg/receiver" tools/gnss/receiver-entry.sh
python3 - "$out" <<'CHECK'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1])
manifest = json.loads((root/'manifest.json').read_text())
payload = manifest['payload']
if 'broker' in payload:
    lib = root/'vendor/lib64/vendorGnssAdapter.so'
    if lib.is_symlink() or hashlib.sha256(lib.read_bytes()).hexdigest() != manifest['external']['/vendor/lib64/vendorGnssAdapter.so']:
        raise ValueError('broker adapter mismatch')
if set(payload) - {'broker'} != {'receiver', 'session-control.sh', 'gps.tar', 'SHA256SUMS'}:
    raise ValueError('unexpected package contents')
for name, expected in payload.items():
    path = root/'vendor/bin/panther_gnss'/name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(name)
CHECK
files=("$pkg/receiver" "$pkg/SHA256SUMS" "$pkg/session-control.sh" "$pkg/gps.tar")
check='sh ./receiver check
tar xf gps.tar adapter-probe vendorGnssAdapter.so
chmod 700 adapter-probe
timeout -k 1 5 env LD_LIBRARY_PATH=$PWD ./adapter-probe --check-loader'
if [[ -f "$pkg/broker" ]]; then
    flags=(-USESSION_TEST)
    command='timeout -k 1 15 ./check-overlay'
    if ((live)); then
        flags=(-DSESSION_TEST)
        command='chmod 700 broker receiver
timeout -k 5 135 ./check-overlay'
        files+=(tools/gnss/hdi/session.sh)
    fi
    sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
    bash tools/gnss/hdi/build.sh "$out/check-hdi"
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -O2 -Wall -Wextra -Werror \
        "${flags[@]}" tools/gnss/check_overlay.c -o "$out/check-hdi/check-overlay"
    files+=("$pkg/broker" "$out/vendor/lib64/vendorGnssAdapter.so" "$out/check-hdi/gnss-hdi" "$out/check-hdi/check-overlay")
    check='tar xf gps.tar adapter-probe
chmod 700 adapter-probe gnss-hdi check-overlay
installed=$(sha256sum /vendor/lib64/vendorGnssAdapter.so)
service=$(pidof location_host)
rc=0
'"$command"' || rc=$?
test "$installed" = "$(sha256sum /vendor/lib64/vendorGnssAdapter.so)"
test "$service" = "$(pidof location_host)"
echo overlay_removed=1
test "$rc" = 0'
elif ((live)); then
    exit 2
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnsscheck.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnsscheck\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f receiver SHA256SUMS session-control.sh gps.tar adapter-probe vendorGnssAdapter.so broker gnss-hdi check-overlay session.sh broker.log && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
for path in "${files[@]}"; do
    file=${path##*/}
    hash=$(shasum -a256 "$path" |cut -d' ' -f1)
    hdc -t "$serial" file send "$path" "$dir/$file"
    phone "sha256sum $dir/$file" |grep "^$hash "
done
phone "set -eu
cd $dir
node=/sys/bus/spi/devices/spi5.0/nstandby
cat /proc/sys/kernel/random/boot_id
before=\$(cat \$node)
unset LD_PRELOAD LD_LIBRARY_PATH
$check
test \"\$before\" = \"\$(cat \$node)\"
echo standby_unchanged=\$before" |tee "$out/check.log"
grep -qx receiver_package=verified "$out/check.log"
if ((live)); then
    grep -qx 'session_exit=0 broker_exit=0' "$out/check.log"
    grep -qx RESTORED "$out/check.log"
    grep -qx overlay_removed=1 "$out/check.log"
    grep -qx standby_unchanged=0 "$out/check.log"
    exit 0
fi
grep -qx 'adapter_loader=system table_size=96' "$out/check.log"
grep -qx standby_unchanged=0 "$out/check.log"
if [[ -f "$pkg/broker" ]]; then
    grep -qx 'adapter_table=96 local_config_rc=0' "$out/check.log"
    grep -qx 'overlay_removed=1' "$out/check.log"
fi
