#!/bin/bash
# Use only after explicit authorization and fth_check.py verification.
set -euo pipefail
serial=${1:?panther USB serial}
d=${2:?verified pair}
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fth.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/fth\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
for file in "$d/goog_touch_interface.ko" "$d/fps_touch_handler.ko" tools/fingerprint/paths-device.sh; do
    name=${file##*/}
    case "$name" in
      goog_touch_interface.ko) hash=203b9e6f21c3d4494047d88a5fbf1ce64c085e9de4d643ffc1aac84982f6f42f ;;
      fps_touch_handler.ko) hash=89aade10b1993a93eab3c38f41a3e2fade5b3b314ae5a75d2594acf0e22fdb06 ;;
      *) hash=$(LC_ALL=C shasum -a256 "$file"|cut -d' ' -f1) ;;
    esac
    hdc -t "$serial" file send "$file" "$dir/$name"
    phone "sha256sum $dir/$name"|grep "^$hash "
done
phone "cd $dir || exit 1; $(cat tools/fingerprint/bind-device.sh)" |tee "$d/bind.log"
grep -qx BOUND "$d/bind.log"
grep -qx RESTORED "$d/bind.log"
