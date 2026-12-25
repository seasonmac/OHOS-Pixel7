#!/bin/bash
# Validate a candidate against the running vendor without starting a receiver.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?receiver package root}
pkg="$out/vendor/bin/panther_gnss"
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
cmp "$pkg/receiver" tools/gnss/receiver-entry.sh
python3 - "$out" <<'CHECK'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1])
payload = json.loads((root/'manifest.json').read_text())['payload']
if set(payload) != {'receiver', 'session-control.sh', 'gps.tar', 'SHA256SUMS'}:
    raise ValueError('unexpected package contents')
for name, expected in payload.items():
    path = root/'vendor/bin/panther_gnss'/name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(name)
CHECK
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnsscheck.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnsscheck\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f receiver SHA256SUMS session-control.sh gps.tar adapter-probe vendorGnssAdapter.so && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
for file in receiver SHA256SUMS session-control.sh gps.tar; do
    hash=$(shasum -a256 "$pkg/$file" |cut -d' ' -f1)
    hdc -t "$serial" file send "$pkg/$file" "$dir/$file"
    phone "sha256sum $dir/$file" |grep "^$hash "
done
phone "set -eu
cd $dir
node=/sys/bus/spi/devices/spi5.0/nstandby
cat /proc/sys/kernel/random/boot_id
before=\$(cat \$node)
sh ./receiver check
tar xf gps.tar adapter-probe vendorGnssAdapter.so
chmod 700 adapter-probe
unset LD_PRELOAD
timeout -k 1 5 env LD_LIBRARY_PATH=$dir ./adapter-probe --check-loader
test \"\$before\" = \"\$(cat \$node)\"
echo standby_unchanged=\$before" |tee "$out/check.log"
grep -qx receiver_package=verified "$out/check.log"
grep -qx 'adapter_loader=system table_size=96' "$out/check.log"
grep -qx standby_unchanged=0 "$out/check.log"
