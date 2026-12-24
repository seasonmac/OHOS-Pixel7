#!/bin/bash
# Transient probes only. Reboot normally afterwards, never hot-unload BCM47765.
set -euo pipefail
target=${1:?USB serial}
modules=${2:?peripheral_check.py output}
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
phone "grep -Fx 'androidboot.slot_suffix = \"_a\"' /proc/bootconfig"
phone 'power-shell dump -a' | grep 'Current State: SLEEP'
test "$(phone 'param get bootevent.boot.completed' | tr -d '[:space:]')" = true
dir=$(phone 'mktemp -d /data/local/tmp/bus.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/bus\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/goodixfp.ko $dir/bcm47765.ko; rmdir $dir"' EXIT
for name in goodixfp bcm47765; do
    case "$name" in
        goodixfp) hash=45c29e006e1199b0876fde076579593a4ed8368adcbb7f7532cb51a26bfc991a ;;
        bcm47765) hash=ff72fb9a8aca77028f693854b0df4cdaa48f15790050678daced84fae1aa6aa2 ;;
    esac
    test "$(LC_ALL=C shasum -a 256 "$modules/$name.ko"|cut -d' ' -f1)" = "$hash"
    hdc -t "$target" file send "$modules/$name.ko" "$dir/$name.ko"
    phone "sha256sum $dir/$name.ko" |grep -F "$hash"
done
result=$(phone "cd $dir || exit 1
$(cat "$(dirname "$0")/bind-device.sh")")
printf '%s\n' "$result"
grep -qx BOUND <<<"$result"
