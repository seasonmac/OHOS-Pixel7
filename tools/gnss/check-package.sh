#!/bin/bash
# Validate a candidate against the running vendor without starting a receiver by default.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?receiver package root}
live=0
case "${3:-}" in
    "") ;;
    --session|--binder-check|--binder-session|--binder-death|--binder-stale) live=1 ;;
    *) exit 2 ;;
esac
candidate=0
if [[ $# -gt 3 ]]; then
    [[ $# == 4 && $4 == --candidate && $3 == --binder-* ]] || exit 2
    candidate=1
fi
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
    service = root/'vendor/lib64/libgnss_interface_service_2.0.z.so'
    if service.exists() or service.is_symlink():
        from tools.gnss.hdi import broker_image as b
        hashes, _ = b.expected(root)
        for name, sha in hashes.items():
            p = root/name[1:]
            b.require(not p.is_symlink() and p.is_file() and b.image.digest(p) == sha, 'bad input '+name)
        b.require(hashes.get(b.SERVICE) in (b.PATCHED_SERVICE, b.INTERVAL_SERVICE), 'wrong HDI service')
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
    service_lib="$out/vendor/lib64/libgnss_interface_service_2.0.z.so"
    if [[ -f $service_lib ]]; then
        if ((candidate)); then echo 'Package already includes a patched service' >&2; exit 2; fi
        files+=("$service_lib")
        candidate=2
    fi
    flags=(-USESSION_TEST)
    command='timeout -k 1 15 ./check-overlay'
    if ((live)); then
        if ((candidate == 1)); then
            bash tools/gnss/hdi/death/link.sh "$out"
            files+=("$out/candidate.so")
        fi
        flags=(-DSESSION_TEST)
        command='chmod 700 broker receiver
timeout -k 5 135 ./check-overlay'
        command="$command run ${3#--}"
        files+=(tools/gnss/hdi/session.sh tools/gnss/hdi/pair.sh)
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
echo overlay_exit=$rc
echo overlay_removed=1
test "$rc" = 0'
elif ((live)); then
    exit 2
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnsscheck.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnsscheck\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f receiver SHA256SUMS session-control.sh gps.tar adapter-probe vendorGnssAdapter.so broker gnss-hdi check-overlay session.sh pair.sh server.log broker.log libgnss_interface_service_2.0.z.so candidate.so old.log active.log && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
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
    if [[ $3 == --binder-* ]]; then
        grep -qx "service_candidate=$candidate" "$out/check.log"
        grep -qx binder_isolated=1 "$out/check.log"
        if [[ $3 == --binder-death ]]; then
            grep -Eq '^abrupt_exit=1 statuses=10 reports=[1-9][0-9]* unexpected=0$' "$out/check.log"
            grep -qx server_alive_after_recovery=1 "$out/check.log"
            grep -qx 'binder_config=0 disable=0' "$out/check.log"
        elif [[ $3 == --binder-stale ]]; then
            grep -qx old_callback_alive=1 "$out/check.log"
            grep -Eq '^post_exit_reports=([2-9]|[1-9][0-9]+)$' "$out/check.log"
            grep -qx unexpected_callback_uid=0 "$out/check.log"
        elif [[ $3 == --binder-session ]]; then
            grep -qx unexpected_callback_uid=0 "$out/check.log"
        fi
        grep -qx binder_pair=verified "$out/check.log"
        grep -qx overlay_removed=1 "$out/check.log"
        grep -qx standby_unchanged=0 "$out/check.log"
        if [[ $3 == --binder-check ]]; then
            grep -qx 'binder_config=0 disable=0' "$out/check.log"
            exit 0
        fi
    fi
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
