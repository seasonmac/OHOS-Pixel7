#!/bin/bash
# Bind the stock controller temporarily. Do not open the NFC device or send commands.
set -euo pipefail
target=${1:?USB serial}
module=${2:?verified st21nfc.ko}
hash=a8c5af6070d3cb9e0801e1f1c6d6de025e893d5e2c5093a16e74fa77ab54a521
test "$(LC_ALL=C shasum -a 256 "$module"|cut -d' ' -f1)" = "$hash"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'mktemp -d /data/local/tmp/nfc.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/nfc\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/st21nfc.ko; rmdir $dir"' EXIT
hdc -t "$target" file send "$module" "$dir/st21nfc.ko"
phone "sha256sum $dir/st21nfc.ko" |grep -F "$hash"
result=$(phone "cd $dir || exit 1
$(cat "$(dirname "$0")/nfc-device.sh")")
printf '%s\n' "$result"
grep -qx released <<<"$result"
