#!/bin/bash
set -euo pipefail
serial=${1:?USB serial}
candidate=${2:?verified 0077 library}
out=${3:?new log directory}
mode=${4:-}
[[ -z "$mode" || "$mode" == --miss ]] || exit 2
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected" {ok=1} END {exit !ok}'
mkdir "$out"
phone() { hdc -t "$serial" shell "$1"; }
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/history.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/history\.[a-zA-Z0-9]{8}$ ]]
echo "$dir" >"$out/dir"
send() {
    hdc -t "$serial" file send "$1" "$dir/$2" >/dev/null
    phone "sha256sum $dir/$2" |grep -qF "$(LC_ALL=C shasum -a256 "$1"|cut -d' ' -f1)"
}
for file in station resolve connect; do send "out/wifi/$file" "$file"; done
for file in history-device.sh reconnect.sh radio.sh; do send "tools/wifi/$file" "$file"; done
send "$candidate" candidate
phone "cd $dir && chmod 700 station resolve connect && chmod 644 candidate && nsenter -t \$(pidof wifi_manager_service) -m -- sh $dir/history-device.sh $dir $mode" >"$out/run.log"
grep -qx RESTORED "$out/run.log"
phone "cd $dir && for f in station resolve connect history-device.sh reconnect.sh radio.sh candidate; do unlink \$f; done; cd /; rmdir $dir"
grep -qx TRIAL_COMPLETE "$out/run.log"
