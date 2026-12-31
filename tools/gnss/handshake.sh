#!/bin/bash
# Short, explicitly authorized receiver-only test. No gpsd or location request.
set -euo pipefail
serial=${1:?panther serial}
d=${2:?private CP2A directory}
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/lhe.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/lhe\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
for f in lhd-stderr.so lhd libhardware_legacy.so lhd.conf SensorHub.patch; do
    src="$d/stage/$f"
    case "$f" in
      libhardware_legacy.so) hash=afbe98cba0ca544db1f8a07fa4ee0fdc0ad23c93a4537f1b2c50c0435bd3dc75; src="$d/lhd-wake.so" ;;
      lhd-stderr.so) hash=ff176fe69718c9f20828975aaf8b6d6401cf2b0ee18fefe39cb0de1b02185e2a; src="$d/$f" ;;
      lhd.conf) hash=4c628dc6e160f8fd2aff4c44275a958cdc405a1f707ede95a6f71ca659ab82ae; src="$d/$f" ;;
      SensorHub.patch) hash=ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55; src="$d/$f" ;;
      *) hash=$(awk -v name="$f" -F'[/ ]' '$NF==name{print $1}' tools/peripherals/cp2a.sha256) ;;
    esac
    [[ $hash =~ ^[0-9a-f]{64}$ ]]
    hdc -t "$serial" file send "$src" "$dir/$f"
    phone "sha256sum $dir/$f" |grep "^$hash "
done
phone "cd $dir || exit 1; $(cat tools/gnss/handshake-device.sh)"|tee "$d/handshake.log"
grep -qx RESTORED "$d/handshake.log"
python3 tools/gnss/check_handshake.py "$d/handshake.log" --patch "$d/SensorHub.patch"
