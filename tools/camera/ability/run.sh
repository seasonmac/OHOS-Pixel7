#!/bin/bash
# Standalone OHOS camera metadata conversion. Never open or publish a sensor.
set -euo pipefail
serial=${1:?USB serial}
log=${2:?validated HWL metadata log}
d=${3:?private work directory}
umask 077
mkdir -p "$d"
bash tools/camera/ability/build.sh "$log" "$d"
phone() { hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
phone 'sha256sum /system/lib64/chipset-sdk/libmetadata.z.so' |grep '^5e0108d4ed5e36c75087a46ccb7088487b88cb1e7ab235c1d6b51e77a61f0dfb '
phone 'sha256sum /system/lib64/chipset-sdk-sp/libc++.so' |grep '^f839c97d9d2e0d121e293009e7c50857c6eb7583c5422d7a1929268c16cb5afd '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/ability.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/ability\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "cd $dir && rm -f ability-probe ability.txt && cd / && rmdir $dir && echo REMOVED" |grep -qx REMOVED
}
trap cleanup EXIT
for name in ability-probe ability.txt; do
    hash=$(LC_ALL=C shasum -a256 "$d/$name" |cut -d' ' -f1)
    hdc -t "$serial" file send "$d/$name" "$dir/$name"
    phone "sha256sum $dir/$name" |grep "^$hash "
done
phone "set -eu
cd $dir
unset LD_PRELOAD LD_LIBRARY_PATH
chmod 700 ability-probe
boot=\$(cat /proc/sys/kernel/random/boot_id)
echo \"\$boot\"
timeout -k 1 10 ./ability-probe ability.txt
test \"\$boot\" = \"\$(cat /proc/sys/kernel/random/boot_id)\"
echo EXIT_OK" |tee "$d/ability.log"
grep -qx 'ABILITY_ROUNDTRIP_OK cameras=2' "$d/ability.log"
grep -qx EXIT_OK "$d/ability.log"
