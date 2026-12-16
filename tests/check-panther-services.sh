#!/usr/bin/env bash
# Read-only device gate. A running sa_main process does not imply a published SA.
set -euo pipefail
target=${1:?Specify the HDC target serial}
root=$(cd "$(dirname "$0")/.." && pwd)
phone() { hdc -t "$target" shell "$1" | tr -d '\r'; }
[[ "$(phone 'param get ohos.boot.hardware')" =~ ^panther[[:space:]]*$ ]]
[[ "$(phone 'param get bootevent.boot.completed')" =~ ^true[[:space:]]*$ ]]
boot=$(phone 'cat /proc/sys/kernel/random/boot_id')
[[ "$boot" =~ ^[0-9a-f-]{36}$ ]]
while read -r digest path; do
    case "$path" in
        /system/lib64/platformsdk/libdhcp_utils.z.so|/system/lib64/libmemmgrservice.z.so|/system/lib64/librender_service.z.so|\
        /system/etc/ressched/res_sched_plugin_switch.xml|/system/lib64/libmedialibrary_data_extension.z.so)
            [[ "$(phone "sha256sum -b $path")" == "$digest" ]]
            echo "Verified $path"
            ;;
    esac
done < "$root/baselines/phone162-system.sha256"
observers=$(phone 'hidumper -s 1909 -a "-e"')
grep 'MemoryManagerService' <<< "$observers"
for observer in MemoryPressure Kswapd AppState ExtConn BgTask Account CommonEvent; do
    grep -E "[[:space:]]${observer}Observer[[:space:]]+Y[[:space:]]*$" <<< "$observers"
done
phone 'hidumper -s 1901 -a "-p"' | grep -E 'libbgtaskmgr_service\.z\.so.*switch on.*running now'
phone 'hidumper -s 8600' | grep XperfService
[[ "$(phone 'cat /proc/sys/kernel/random/boot_id')" == "$boot" ]]
