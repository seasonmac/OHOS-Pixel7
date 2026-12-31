#!/bin/bash
set -euo pipefail
export LC_ALL=C
target=${1:?panther HDC serial}
bin=${2:?path to auto-test}
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/platformsdk/libdisplaymgr.z.so' |grep '^173f75fa13a86d8558f2fecd2e1192d6e3c012aa9f28d5f1aa36debb7fd43a2e '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/auto.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/auto\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/probe"
phone "sha256sum $dir/probe"|grep -F "$(shasum -a 256 "$bin"|cut -d' ' -f1)"
before=$(phone "chmod 700 $dir/probe && power-shell wakeup; sleep 2; hidumper -s DisplayPowerManagerService; $dir/probe")
printf '%s\n' "$before"
case ${3:-} in
    "") exit 0 ;;
    --trial) cycle="" ;;
    --cycle) cycle="power-shell suspend; sleep 2; snapshot; power-shell wakeup; sleep 2; snapshot;" ;;
    *) exit 2 ;;
esac
result=$(phone "snapshot(){ hidumper -s DisplayPowerManagerService; hidumper -s SensorService -a '-o'; }
$dir/probe --trial & p=\$!
sleep 3; snapshot; $cycle
wait \$p; echo rc=\$?; snapshot")
printf '%s\n' "$result"
grep -qx 'rc=0' <<< "$result"
printf '%s\n' "$before" "$result" | python3 "$(dirname "$0")/check_auto.py" /dev/stdin "$3"
