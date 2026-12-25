#!/bin/bash
# No location request, no service registration, no receiver, no daemon restart.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?private work directory}
src=$(cd "$(dirname "$0")" && pwd)
umask 077
bash "$src/build.sh" "$out"
phone() { hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
while read -r hash file; do
    phone "sha256sum $file" </dev/null |grep -Fqx "$hash  $file"
done <"$src/system.sha256"
phone 'sha256sum /vendor/lib64/libgnss_interface_service_2.0.z.so' |grep '^6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d '
mode=remote
if [[ ${3:-} == --config ]]; then
    phone 'sha256sum /vendor/lib64/vendorGnssAdapter.so' |grep '^ee2288ae8a97435d976f980c243f615607b856fe21c1d1c88b5c00184a5079b6 '
    mode=remote-config
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnss-hdi.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnss-hdi\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "cd $dir && rm -f gnss-hdi vendorGnssAdapter.so && cd / && rmdir $dir && echo REMOVED" |grep -qx REMOVED
}
trap cleanup EXIT
for file in gnss-hdi vendorGnssAdapter.so; do
    hash=$(shasum -a256 "$out/$file" |cut -d' ' -f1)
    hdc -t "$serial" file send "$out/$file" "$dir/$file"
    phone "sha256sum $dir/$file" |grep "^$hash "
done
phone "set -eu
cd $dir
chmod 700 gnss-hdi
unset LD_PRELOAD LD_LIBRARY_PATH
boot=\$(cat /proc/sys/kernel/random/boot_id)
rc=0
timeout -k 1 10 ./gnss-hdi $mode || rc=\$?
echo remote_exit=\$rc
rc=0
timeout -k 1 10 env LD_LIBRARY_PATH=$dir ./gnss-hdi local || rc=\$?
echo local_exit=\$rc
test \"\$boot\" = \"\$(cat /proc/sys/kernel/random/boot_id)\"
echo HDI_PROBE_DONE" |tee "$out/hdi.log"
python3 -B "$src/check.py" "$out/hdi.log" "${3:-}"
