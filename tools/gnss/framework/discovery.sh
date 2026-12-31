#!/bin/bash
# Only the probe executable enters the private USB staging directory.
set -euo pipefail
export LC_ALL=C
umask 077
serial=${1:?USB serial}
out=${2:-out/trio2/gnss-framework/discovery}
here=$(cd "$(dirname "$0")" && pwd)
export SYSTEM_IMG=${SYSTEM_IMG:-out/trio2/gnss01/system.img}
GNSS_DISCOVERY_ONLY=1 GNSS_SESSION_TEST=0 bash "$here/../hdi/build.sh" "$out"
phone() { hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v | awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'id -u')" = 0
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
while read -r hash path; do
    phone "sha256sum $path" </dev/null | grep -Fqx "$hash  $path"
done <"$here/../hdi/system.sha256"
phone 'sha256sum /system/lib64/chipset-sdk-sp/libbegetutil.z.so' |
    grep -Fqx 'd22bd9210eaaf3805d7c0e3cd9fc86ff540518b8e2c51e1f360171ff656b2cdb  /system/lib64/chipset-sdk-sp/libbegetutil.z.so'
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnss-discovery.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/gnss-discovery\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "cd $dir && rm -f gnss-discovery && cd / && rmdir $dir && echo REMOVED" | grep -Fxq REMOVED
}
trap cleanup EXIT
hash=$(shasum -a256 "$out/gnss-discovery" | cut -d' ' -f1)
hdc -t "$serial" file send "$out/gnss-discovery" "$dir/gnss-discovery"
phone "sha256sum $dir/gnss-discovery" | grep -Fqx "$hash  $dir/gnss-discovery"
phone "set -eu
cd $dir
chmod 700 gnss-discovery
unset LD_PRELOAD LD_LIBRARY_PATH
boot=\$(cat /proc/sys/kernel/random/boot_id)
rc=0
timeout -k 1 12 ./gnss-discovery || rc=\$?
echo discovery_exit=\$rc
test \"\$boot\" = \"\$(cat /proc/sys/kernel/random/boot_id)\"
echo discovery_done=1" | tee "$out/discovery.log"
for line in 'uid=1021 panther=1 gps_supported=1' 'service_list_rc=0 published=1' \
    'default_version_rc=0 major=2 minor=0' 'discovery_exit=0' 'discovery_done=1'; do
    grep -Fqx "$line" "$out/discovery.log"
done
grep -Eq '^device_list_rc=0 location_host=1 gnss=1 agnss=[01] geofence=[01]$' "$out/discovery.log"
