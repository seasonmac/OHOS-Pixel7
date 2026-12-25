#!/bin/bash
# CP3A dependency validation only. Never call a fingerprint or authentication entry point.
set -euo pipefail
serial=${1:?USB serial}
root=${2:?CP3A working directory}
umask 077
work=$(mktemp -d "$root/goodix.XXXXXXXX")
echo "work=$work"
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
bin=$ndk/toolchains/llvm/prebuilt/${NDK_HOST_TAG:-darwin-x86_64}/bin
"$bin/aarch64-linux-android35-clang" -O2 -Wall -Wextra -Werror -s tools/peripherals/load-private.c -ldl -o "$work/load-private"
python3 tools/fingerprint/storage_stage.py "$root" "$work" goodix
hash=$(LC_ALL=C shasum -a256 "$work/storage.tar" |cut -d' ' -f1)
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
test "$(phone 'uname -r'|tr -d '\r')" = 6.1.162-android14-11-panther-ohos61
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gfix.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/gfix\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir && test ! -e $dir && echo REMOVED" |tr -d "\r" |grep -qx REMOVED' EXIT
hdc -t "$serial" file send "$work/storage.tar" "$dir/inputs.tar"
phone "set -eu
cd $dir
sha256sum inputs.tar |grep '^$hash '
$(cat <<'DEVICE'
unset LD_PRELOAD LD_LIBRARY_PATH
boot=$(cat /proc/sys/kernel/random/boot_id)
grep -Fq 'Project: cloudripper, Build: 15729144, Built: 23:32:29 Jun 25 2026' /sys/devices/platform/trusty/trusty_version
for p in /dev/goodix_fp /dev/fth_fd /dev/trusty-ipc-dev0 /dev/dma_heap/system /dev/binder /dev/vndbinder \
         /sys/class/backlight/panel0-backlight/local_hbm_mode /sys/class/backlight/panel0-backlight/local_hbm_delay_frames \
         /sys/class/backlight/panel0-backlight/local_hbm_max_timeout /sys/devices/platform/exynos-drm/primary-panel/op_hz; do
    if test -e "$p"; then echo "present $p"; else echo "unseen $p"; fi
done
mkdir isolated
cd isolated
tar xf ../inputs.tar
sha256sum -cs SHA256SUMS
test ! -e ./g7.app
test ! -e ./storageproxyd
test ! -e ./trusty_apploader
echo VERIFIED
svc=android.hardware.biometrics.fingerprint-service.goodix
chmod 700 linker64 load-private
LD_LIBRARY_PATH="$PWD" "$PWD/linker64" --list "$PWD/$svc" 2>&1
echo LISTED
mkdir -p vendor/panther
mv *.so vendor/panther/
chmod 755 . vendor vendor/panther
chmod 644 vendor/panther/*.so
LD_LIBRARY_PATH="$PWD/vendor/panther:/vendor/panther" "$PWD/linker64" "$PWD/load-private" goodix 2>&1
test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
echo COMPLETE
DEVICE
)" |tr -d '\r' |tee "$work/check.log"
grep -qx VERIFIED "$work/check.log"
grep -qx LISTED "$work/check.log"
grep -Fq "libgf_hal.so => $dir/isolated/libgf_hal.so" "$work/check.log"
grep -qx 'relocated=libgf_hal.so uid=65534 entry_called=0' "$work/check.log"
grep -qx COMPLETE "$work/check.log"
