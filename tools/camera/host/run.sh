#!/bin/bash
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?private probe directory}
vdi=libpanther_camera_vdi.z.so
phone(){ hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/chipset-sdk-sp/libhdf_host.z.so' |grep '^5d2ee26242ea481df6ddd261ed326c72b5cb91e81fff79d9898188587fb7010f '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/camhost.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/camhost\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f probe $vdi && cd / && rmdir $dir && echo REMOVED" |grep -qx REMOVED' EXIT
for file in probe "$vdi"; do
    hash=$(shasum -a256 "$out/$file" |cut -d' ' -f1)
    hdc -t "$serial" file send "$out/$file" "$dir/$file"
    phone "sha256sum $dir/$file"|grep "^$hash "
done
phone "set -eu
cd $dir
chmod 700 probe
chmod 644 $vdi
unset LD_LIBRARY_PATH LD_PRELOAD
before=\$(pidof camera_service)
cat /proc/sys/kernel/random/boot_id
test ! -e /vendor/lib64/$vdi
timeout -k 1 15 ./probe
test ! -e /vendor/lib64/$vdi
test \"\$before\" = \"\$(pidof camera_service)\"
echo CLEAN" | tee "$out/host.log"
grep -qx 'VDI_OK version=1 cameras=2 closed=1' "$out/host.log"
grep -qx CLEAN "$out/host.log"
