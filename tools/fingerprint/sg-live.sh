#!/bin/bash
# Verify SCSI generic binding only. Never open a SCSI device.
set -euo pipefail
serial=${1:?panther serial}
d=${2:?new private directory}
mkdir "$d"
python3 tools/fingerprint/sg_check.py .build/device-reference/vendor_kernel_boot.img out/p1-kernel/link02/Module.symvers "$d/sg.ko"
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/sgcheck.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/sgcheck\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/sg.ko || unlink $dir/sg.ko; rmdir $dir"' EXIT
hdc -t "$serial" file send "$d/sg.ko" "$dir/sg.ko"
phone "sha256sum $dir/sg.ko" |grep '^33fda25af2e034fc876be1e2277d8f3b6177dd81634f13c49636b2f8eccf1ddc '
phone "cd $dir || exit 1; $(cat <<'DEVICE'
set -eu
boot=$(cat /proc/sys/kernel/random/boot_id)
echo "$boot"
absent() {
    test ! -d /sys/module/sg
    test ! -d /sys/class/scsi_generic
    test ! -e /dev/sg1
}
absent
cleanup() {
    rmmod sg || { echo UNLOAD_FAILED; return 1; }
    sleep 1
    absent
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    echo RESTORED
}
insmod ./sg.ko
trap cleanup EXIT
sleep 1
grep -x live /sys/module/sg/initstate
ls -l /dev/sg*
for path in /sys/class/scsi_generic/sg*; do
    readlink "$path"
    cat "$path/device/type"
done
test -c /dev/sg1
test "$(cat /sys/module/sg/refcnt)" = 0
echo BOUND
DEVICE
)" |tee "$d/sg.log"
grep -qx BOUND "$d/sg.log"
grep -qx RESTORED "$d/sg.log"
