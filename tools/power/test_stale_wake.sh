#!/bin/bash
# Controlled DMS-only ON request. Always attempt normal wake and restore on failure.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
mode=${2:?baseline or candidate}
case "$mode" in
baseline) lib=dbdfe1b992efc6bfee68583c6a91e051ff79166811b5a9ef5e5b0c327ba868be ;;
candidate) lib=c4db87fc2781c0a9be1ab0da9fd3e61d0524f50be5fbafb6c0183ad10ecb2586 ;;
*) exit 1 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
phone(){ hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/libdm.z.so' |grep '^c7e0489f020bf3fb53d048753be9b11ffed2aaa5ded410f7c8a25b22c6bbe553 '
phone 'sha256sum /system/lib64/libdms.z.so' |grep "^$lib "
work=$(mktemp -d)
tmp=
restore=0
cleanup(){
    if [[ $restore == 1 ]]; then bash "$here/resync.sh" "$serial" wake || phone 'power-shell wakeup'; fi
    rm -f "$work/resync"
    rmdir "$work"
    if [[ $tmp =~ ^/data/local/tmp/wake\.[a-zA-Z0-9]{8}$ ]]; then
        phone "rm -f $tmp/resync; rmdir $tmp && echo CLEAN" |grep -x CLEAN
    fi
}
trap cleanup EXIT
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -DPANTHER_WAKE_TEST -Wall -Werror "$here/resync.c" -ldl -o "$work/resync"
tmp=$(phone 'umask 077; mktemp -d /data/local/tmp/wake.XXXXXXXX')
[[ $tmp =~ ^/data/local/tmp/wake\.[a-zA-Z0-9]{8}$ ]]
hdc -t "$serial" file send "$work/resync" "$tmp/resync"
hash=$(shasum -a256 "$work/resync"|cut -d' ' -f1)
phone "sha256sum $tmp/resync"|grep "^$hash "
phone "chmod 700 $tmp/resync"
stamp(){ phone 'cat /proc/sys/kernel/random/boot_id; pidof foundation; pidof render_service; pidof composer_host'; }
state(){ phone "hidumper -s PowerManagerService -a '-s' |grep 'Current State:'; cat /sys/class/backlight/panel0-backlight/bl_power; timeout 4 $tmp/resync query"; }
before=$(stamp)
echo "$before"
restore=1
if ! state |grep -q 'Current State: SLEEP'; then phone 'power-shell suspend; sleep 2'; fi
initial=$(state)
echo "$initial"
[[ $initial == *'Current State: SLEEP'*$'\n4\ndms=1\nrs_power=3' ]]
phone "timeout 4 $tmp/resync request-on; sleep 1"
stale=$(state)
echo "$stale"
[[ $stale == *'Current State: SLEEP'*$'\n4\ndms=2\nrs_power=3' ]]
phone 'power-shell wakeup; sleep 2'
result=$(state)
echo "$result"
test "$before" = "$(stamp)"
if [[ $mode == baseline ]]; then
    [[ $result == *'Current State: SLEEP'*$'\n4\ndms=2\nrs_power=3' ]]
    echo BASELINE_REPRODUCED
else
    [[ $result == *'Current State: AWAKE'*$'\n0\ndms=2\nrs_power=0' ]]
    restore=0
    echo CANDIDATE_AWAKE
fi
