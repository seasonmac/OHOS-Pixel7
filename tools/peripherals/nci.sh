#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?USB serial}
out=${2:?new log directory}
flag=-UTEST_DURATION
marker=INIT_OK
case ${3:-init} in
    init) ;;
    --duration) flag=-DTEST_DURATION; marker=DURATION_OK ;;
    *) exit 2 ;;
esac
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=gnu11 \
    "$flag" -O2 -Wall -Wextra -Werror tools/peripherals/nci.c -o "$out/probe"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/modules/st21nfc.ko'|grep '^a8c5af6070d3cb9e0801e1f1c6d6de025e893d5e2c5093a16e74fa77ab54a521 '
dir=$(phone 'mktemp -d /data/local/tmp/nci.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/nci\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/probe" "$dir/probe"
phone "sha256sum $dir/probe" | grep -F "$(LC_ALL=C shasum -a 256 "$out/probe"|cut -d' ' -f1)"
phone "cd $dir && chmod 700 probe || exit 1
cat /proc/sys/kernel/random/boot_id
readlink /sys/bus/i2c/devices/8-0008/driver |grep '/drivers/st21nfc$' || exit 1
test -c /dev/st21nfc && test -z \"\$(pidof nfc_service)\" || exit 1
./probe
echo rc=\$?" |tee "$out/run.log"
grep -qx "$marker" "$out/run.log"
if grep -qx rc=7 "$out/run.log"; then
    echo 'NCI init passed, controller did not preserve configuration' >&2
    exit 7
fi
grep -qx rc=0 "$out/run.log"
