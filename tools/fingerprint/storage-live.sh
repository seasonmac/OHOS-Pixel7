#!/bin/bash
# Explicit modes only. storage/app/version/init can change persistent secure storage.
set -euo pipefail
if [[ $# != 3 || ! $3 =~ ^(deps|storage|app|version|init)$ ]]; then
    echo "usage: bash $0 USB_SERIAL out/trio2 deps|storage|app|version|init" >&2
    exit 2
fi
serial=${1:?USB serial}
root=${2:?private workdir}
mode=$3
umask 077
work=$(mktemp -d "$root/storage-$mode.XXXXXXXX")
echo "work=$work"
bash tools/fingerprint/build-storage-bridge.sh "$work/storage-bridge.so"
if [[ $mode != deps ]]; then
    sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Wextra \
        -Werror tools/fingerprint/trusty-session.c -o "$work/session"
    python3 tools/fingerprint/sg_check.py .build/device-reference/vendor_kernel_boot.img \
        out/p1-kernel/link02/Module.symvers "$work/sg.ko"
fi
if [[ $mode == version ]]; then
    bash tools/fingerprint/build-goodix-version.sh "$root/cp3a-fp/private" "$work/goodix-version"
elif [[ $mode == init ]]; then
    bash tools/fingerprint/build-goodix-init.sh "$root/cp3a-fp/private" "$work"
fi
python3 tools/fingerprint/storage_stage.py "$root" "$work" "$mode"
hash=$(LC_ALL=C shasum -a 256 "$work/storage.tar" |cut -d' ' -f1)
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
check=$(cat <<'DEVICE'
set -eu
test "$(id -u)" = 0
test "$(uname -r)" = 6.1.162-android14-11-panther-ohos61
grep -Eq '^androidboot[.]bootloader[[:space:]]*=[[:space:]]*"?cloudripper-17[.]0-15902555"?[[:space:]]*$' /proc/bootconfig
grep -Fq 'Project: cloudripper, Build: 15729144, Built: 23:32:29 Jun 25 2026' /sys/devices/platform/trusty/trusty_version
test -c /dev/trusty-ipc-dev0
test -c /dev/dma_heap/system
echo VERSION_OK
DEVICE
)
phone "$check" |tr -d '\r' |grep -qx VERSION_OK
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fpstor.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/fpstor\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "cd $dir && rm -f storage.tar *.so SHA256SUMS session sg.ko storageproxyd trusty_apploader linker64 g7.app goodix-version goodix-init && cd / && rmdir $dir && echo REMOVED" |tr -d '\r' |grep -qx REMOVED
}
trap cleanup EXIT
hdc -t "$serial" file send "$work/storage.tar" "$dir/storage.tar"
phone "$check
cd $dir
mode=$mode
sha256sum storage.tar |grep '^$hash '
$(cat <<'DEVICE'
tar xf storage.tar
sha256sum -cs SHA256SUMS
echo VERIFIED
chown 0:1000 . *.so storageproxyd trusty_apploader linker64
chmod 0640 *.so
chmod 0750 . storageproxyd trusty_apploader linker64
if [ "$mode" = version ] || [ "$mode" = init ]; then
    test -c /dev/goodix_fp
    if ls -l /proc/[0-9]*/fd/* 2>/dev/null |grep -q ' -> /dev/goodix_fp$'; then exit 1; fi
    chown 0:1000 "goodix-$mode"
    chmod 0750 "goodix-$mode"
fi
if [ "$mode" = init ]; then
    idle() {
        test "$(cat /sys/module/goodixfp/refcnt)" = 0
        test "$(cat /sys/class/backlight/panel0-backlight/local_hbm_mode)" = 0
    }
    idle
fi
if [ "$mode" = app ]; then
    chown 0:1000 g7.app
    chmod 0640 g7.app
else
    test ! -e g7.app
fi
unset LD_PRELOAD LD_LIBRARY_PATH
for exe in storageproxyd trusty_apploader; do
    echo "BEGIN $exe"
    LD_LIBRARY_PATH="$PWD" "$PWD/linker64" --list "$PWD/$exe" 2>&1
    echo "LISTED $exe"
done
echo DEPS_OK
if [ "$mode" = deps ]; then exit 0; fi
test -b /dev/block/by-name/persist
test "$(readlink /dev/block/by-name/persist)" = /dev/block/sda1
if grep -Eq '(/persist |/sda1 )' /proc/mounts; then exit 1; fi
if pidof storageproxyd trusty_apploader vold servicemanager session; then exit 1; fi
test ! -d /sys/module/sg
test ! -d /sys/class/scsi_generic
test ! -e /dev/sg1
chown 0:1000 session
chmod 0750 session
chmod 0600 sg.ko
boot=$(cat /proc/sys/kernel/random/boot_id)
restore() {
    rmmod sg || { echo UNLOAD_FAILED; return 1; }
    sleep 1
    test ! -d /sys/module/sg
    test ! -d /sys/class/scsi_generic
    test ! -e /dev/sg1
    test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
    if grep -Eq '(/persist |/sda1 )' /proc/mounts; then exit 1; fi
    echo RESTORED
}
insmod ./sg.ko
trap restore EXIT
sleep 1
grep -x live /sys/module/sg/initstate
test -c /dev/sg1
test "$(cat /sys/class/scsi_generic/sg1/dev)" = 21:1
test "$(cat /sys/class/scsi_generic/sg1/device/type)" = 30
readlink /sys/class/scsi_generic/sg1 |grep '/14700000.ufs/host0/target0:0:0/0:0:0:49476/scsi_generic/sg1$'
test "$(cat /sys/module/sg/refcnt)" = 0
./session "$mode"
if [ "$mode" = init ]; then idle; fi
echo SESSION_EXIT_OK
DEVICE
)" |tr -d '\r' |tee "$work/live.log"
expect() { test "$(grep -cx "$1" "$work/live.log")" = 1; }
expect VERIFIED
expect DEPS_OK
expect 'LISTED storageproxyd'
expect 'LISTED trusty_apploader'
grep -Fq "libtrusty.so => $dir/libtrusty.so" "$work/live.log"
case "$mode" in
    deps) exit 0 ;;
    storage) expect STORAGE_OK ;;
    app) expect APP_OK ;;
    init)
        expect 'hal_init=0 ready=1'
        expect 'hal_version=V26[.]02[.]01[.]86'
        expect 'sensor_family=3 customized_sensor=1 init_thread_running=0'
        expect 'sensor_ui_ready=0'
        expect hal_released=1
        expect HAL_INIT_OK ;;
    version) expect GOODIX_VERSION_OK; expect VERSION_QUERY_OK ;;
esac
expect SESSION_EXIT_OK
expect RESTORED
if [[ $mode == init ]]; then
    python3 tools/fingerprint/static_config.py "$root/cp3a-fp/private/libgf_hal.so" "$work/live.log" |tee "$work/static_config.log"
fi
