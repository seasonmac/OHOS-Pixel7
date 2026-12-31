#!/bin/bash
# Recover a stale DMS ON state without restarting the compositor or changing brightness.
set -euo pipefail
export LC_ALL=C
serial=${1:?Pixel 7 USB serial}
action=${2:-query}
[[ $action == query || $action == wake ]]
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/libdm.z.so' |grep '^c7e0489f020bf3fb53d048753be9b11ffed2aaa5ded410f7c8a25b22c6bbe553 '
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
work=$(mktemp -d)
tmp=
cleanup(){
    rm -f "$work/resync"
    rmdir "$work"
    if [[ $tmp =~ ^/data/local/tmp/wake\.[a-zA-Z0-9]{8}$ ]]; then
        phone "rm -f $tmp/resync; rmdir $tmp && echo CLEAN" |grep -x CLEAN
    fi
}
trap cleanup EXIT
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Werror "$(dirname "$0")/resync.c" -ldl -o "$work/resync"
tmp=$(phone 'umask 077; mktemp -d /data/local/tmp/wake.XXXXXXXX')
[[ $tmp =~ ^/data/local/tmp/wake\.[a-zA-Z0-9]{8}$ ]]
hdc -t "$serial" file send "$work/resync" "$tmp/resync"
hash=$(shasum -a256 "$work/resync"|cut -d' ' -f1)
phone "sha256sum $tmp/resync"|grep "^$hash "
phone "chmod 700 $tmp/resync"
state(){ phone 'hidumper -s PowerManagerService -a "-s" |grep "Current State:"; cat /sys/class/backlight/panel0-backlight/bl_power'; }
state
report=$(phone "timeout 4 $tmp/resync query")
echo "$report"
grep -qx 'dms=[0-9][0-9]*' <<<"$report"
grep -qx 'rs_power=[0-9][0-9]*' <<<"$report"
if [[ $action == wake ]]; then
    # Recheck both physical and logical states before changing anything.
    phone "hidumper -s PowerManagerService -a '-s' |grep 'Current State: SLEEP' && timeout 4 $tmp/resync sync-off; sleep 1; power-shell wakeup; sleep 2"
    status=$(state)
    echo "$status"
    grep -q 'Current State: AWAKE' <<<"$status"
    grep -qx '0' <<<"$status"
    phone "timeout 4 $tmp/resync query"|grep -x dms=2
fi
