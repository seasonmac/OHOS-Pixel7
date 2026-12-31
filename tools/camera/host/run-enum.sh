#!/bin/bash
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?probe directory}
mode=${3:-check}
[[ $mode == check || $mode == trial || $mode == kit ]]
hap=${CAMERA_LIST_HAP:-0}
[[ $hap == 0 || $hap == 1 ]]
vdi=libpanther_camera_vdi.z.so
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
display=${HWL_KIT_DISPLAY:-0}
[[ $display == 0 || ( $display == 1 && $mode == kit ) ]]
live=${HWL_KIT_LIVE:-0}
[[ $live == 0 || ( $live == 1 && $mode == kit && $display == 0 ) ]]
stream=${HWL_KIT_STREAM:-0}
[[ $stream == 0 || ( $stream == 1 && $mode == kit && $display == 0 && $live == 0 ) ]]
trial=enum-trial
if [[ $mode == kit ]]; then
    [[ $hap == 0 ]]
    trial=kit-trial
    if [[ $stream == 1 ]]; then trial=kit-stream; fi
    if [[ $display == 1 ]]; then trial=kit-display; fi
    "$sdk/llvm/bin/llvm-readelf" --wide --dyn-syms "$out/$vdi" | grep 'GLOBAL .* pantherCameraKitSynthetic$'
else
    python3 "$(dirname "$0")/../vdi/check_enum.py" "$sdk/llvm/bin/llvm-readelf" "$out/$vdi"
fi
shasum -a256 "$out/camera_host_config.hcb" | grep '^0afaeea4a2248d93f5b14570132aea57f3f7f6a159fa6cb2861a9bfc654a90db '
phone(){ hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/chipset-sdk-sp/libhdf_host.z.so' |grep '^5d2ee26242ea481df6ddd261ed326c72b5cb91e81fff79d9898188587fb7010f '
phone 'sha256sum /vendor/lib64/libcamera_host_service_1.0.z.so' |grep '^b9987448b91eb4c42969bc588c32adf42b0593479d70b1d06dcf09dd2387166b '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/camenum.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/camenum\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "set -e
cd $dir
rm -f probe list camera_host_config.hcb $vdi trial.log
cd /
rmdir $dir
echo REMOVED" |grep -x REMOVED
}
trap cleanup EXIT
for file in probe list camera_host_config.hcb "$vdi"; do
    hash=$(shasum -a256 "$out/$file" |cut -d' ' -f1)
    hdc -t "$serial" file send "$out/$file" "$dir/$file"
    phone "sha256sum $dir/$file"|grep "^$hash "
done
log=$out/enum-$mode.log
phone "set -eu
cd $dir
chmod 700 probe list
chmod 644 camera_host_config.hcb $vdi
unset LD_LIBRARY_PATH LD_PRELOAD
before=\$(pidof camera_service)
cat /proc/sys/kernel/random/boot_id
test ! -e /vendor/lib64/$vdi
test ! -e /vendor/etc/hdfconfig/camera_host_config.hcb
test -z \"\$(pidof camera_host || true)\"
probe() {
    LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk timeout -k 1 15 ./probe \"\$1\"
}
$(cat "$(dirname "$0")/kit-device.sh")
probe absent
if test $mode != kit; then probe enum-check; fi
if test $mode != check; then
    timeout 3 ./list || echo baseline=\$?
    probe $trial >trial.log 2>&1 &
    child=\$!
    sleep 1
    if grep -qx 'publish=0' trial.log; then
        timeout 3 ./list || echo during=\$?
        if test $mode = kit; then
            kit_stream=$stream
            kit_live=$live
            kit_display=$display
            kit_app || echo app_failed=1
        fi
        if test $hap = 1; then
            aa start -a EntryAbility -b org.panther.devprobe -W || true
            sleep 1
            pid=\$(pidof org.panther.devprobe || true)
            if test -n \"\$pid\"; then
                hilog -x -P \"\$pid\" -T DevProbe | grep 'Camera ' || true
            fi
        fi
    fi
    wait \$child || echo trial=\$?
    cat trial.log
    if test $mode = kit; then kit_result || echo app_failed=1; fi
    probe absent
    sleep 1
    timeout 3 ./list || echo after=\$?
fi
test ! -e /vendor/lib64/$vdi
test \"\$before\" = \"\$(pidof camera_service)\"
echo CLEAN" |tee "$log"
grep -qx CLEAN "$log"
if [[ $mode == kit ]]; then
    source=(--synthetic)
    if [[ $stream == 1 ]]; then source+=(--stream); fi
    if [[ $live == 1 ]]; then source+=(--live); fi
    if [[ $display == 1 ]]; then source=(--display); fi
    python3 -B "$(dirname "$0")/../bridge/check_kit.py" "${source[@]}" "$log"
    grep -qx 'synthetic_reaped=1' "$log"
    test "$(grep -c 'KitProbe: completed=2$' "$log")" = 1
    if grep -Eq 'app_failed=|KitProbe: (error|stop_error)=' "$log"; then exit 1; fi
    if [[ $stream == 0 ]]; then test "$(grep -c '^synthetic_command=4 ' "$log")" = 16; fi
else
    grep -qx 'enum_released=1 rc=0' "$log"
fi
if [[ $mode != check ]]; then
    grep -qx 'publish=0' "$log"
    grep -qx 'remove=0' "$log"
    grep -qx 'front=1 back=1' "$log"
    grep -qx 'baseline=2' "$log"
    grep -qx 'after=2' "$log"
    test "$(grep -cx 'hdf_camera=0 total=13' "$log")" = 4
    grep -qx 'hdf_camera=1 total=14' "$log"
    test "$(grep -cx 'list=7400101 count=0' "$log")" = 2
    test "$(grep -cx 'list=0 count=2' "$log")" = 1
    for i in 0 1; do grep -qx "camera=$i query=0 preview640=1" "$log"; done
    if [[ $hap == 1 ]]; then grep -q 'Camera count=2 front=1 back=1' "$log"; fi
    ! grep -Eq '^(trial|during)=' "$log" || exit 1
fi
