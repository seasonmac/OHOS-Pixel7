#!/bin/bash
# Compare the installed VDI and two local builds in separate non-playing processes.
set -euo pipefail
target=${1:?Pixel serial}
control=${2:?control build}
presets=${3:?presets build}
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
lib=libhdi_vibrator_impl.z.so
state=/sys/bus/i2c/devices/8-0043/default/vibe_state
host=$(phone 'pidof vibrator_host'|tr -d '\r')
[[ $host =~ ^[0-9]+$ ]]
test "$(phone "cat $state"|tr -d '\r')" = 0
dir=$(phone 'mktemp -d /data/local/tmp/vdi.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/vdi\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/probe $dir/control.so $dir/presets.so; rmdir $dir"' EXIT
send() {
    hdc -t "$target" file send "$1" "$dir/$2" >/dev/null
    phone "sha256sum $dir/$2" |grep -F "$(LC_ALL=C shasum -a 256 "$1" |cut -d' ' -f1)"
}
send "$presets/probe" probe
send "$control/$lib" control.so
send "$presets/$lib" presets.so
result=$(phone "set -e
cd $dir
chmod 700 probe
sha256sum /vendor/lib64/$lib
./probe /vendor/lib64/$lib control
./probe $dir/control.so control
./probe $dir/presets.so presets
test \"\$(pidof vibrator_host)\" = $host
test \"\$(cat $state)\" = 0
echo COMPLETE")
printf '%s\n' "$result"
test "$(grep -cx VDI_OK <<<"$result")" = 3
grep -qx COMPLETE <<<"$result"
