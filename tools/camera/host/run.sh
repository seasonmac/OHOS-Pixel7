#!/bin/bash
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
out=${2:?private probe directory}
vdi=libpanther_camera_vdi.z.so
mode=
driver=driver
if [[ ${HWL_DRIVER_CONFIG:-0} == 1 ]]; then driver=driver-config; fi
if [[ ${HWL_DRIVER_CAPTURE:-0} == 1 ]]; then
    [[ ${HWL_PREVIEW:-0} == 1 ]]
    driver=driver-capture
fi
if [[ ${HWL_DRIVER_REPEAT:-0} == 1 ]]; then
    [[ ${HWL_PREVIEW:-0} == 1 && $driver == driver && ${HWL_CP2A_DRIVER:-0} == 0 ]]
    driver=driver-repeat
fi
launcher=
run_driver="LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk timeout -k 1 15 ./probe $driver"
if [[ ${HWL_DRIVER_BINDER:-0} == 1 ]]; then
    [[ $driver == driver-repeat ]]
    launcher=camera-pair
    run_driver='chmod 700 camera-pair
mkdir work
chmod 755 work
mv camera_host_config.hcb libpanther_camera_vdi.z.so work/
cd work
timeout -k 1 20 ../camera-pair pair-stage'
fi
frames=1
graphic=24
if [[ ${HWL_PREVIEW:-0} == 1 ]]; then mode=synthetic; fi
if [[ ${HWL_BURST:-0} == 1 ]]; then
    [[ $mode == synthetic ]]
    mode=synthetic-burst
    frames=8
    graphic=25
fi
if [[ ${HWL_REPEAT:-0} == 1 ]]; then
    [[ $mode == synthetic-burst ]]
    mode=synthetic-repeat
fi
phone(){ hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/chipset-sdk-sp/libhdf_host.z.so' |grep '^5d2ee26242ea481df6ddd261ed326c72b5cb91e81fff79d9898188587fb7010f '
phone 'sha256sum /vendor/lib64/libcamera_host_service_1.0.z.so' |grep '^b9987448b91eb4c42969bc588c32adf42b0593479d70b1d06dcf09dd2387166b '
if [[ -n $launcher ]]; then
    phone 'sha256sum /vendor/lib64/liballocator_service_1.4.z.so' |grep '^e522fef19bcb945f1d90f52d268fe72cd52e6ca549d6b4cbf5f239ebb0250782 '
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/camhost.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/camhost\.[a-zA-Z0-9]{8}$ ]]
cleanup() {
    phone "set -e
cd $dir
if test -d work; then rm -f work/camera_host_config.hcb work/$vdi; rmdir work; fi
rm -f probe camera_host_config.hcb $vdi $launcher
cd /
rmdir $dir
echo REMOVED" |grep -qx REMOVED
}
trap cleanup EXIT
for file in probe camera_host_config.hcb "$vdi" $launcher; do
    hash=$(shasum -a256 "$out/$file" |cut -d' ' -f1)
    hdc -t "$serial" file send "$out/$file" "$dir/$file"
    phone "sha256sum $dir/$file"|grep "^$hash "
done
phone "set -eu
cd $dir
chmod 700 probe
chmod 644 camera_host_config.hcb $vdi
unset LD_LIBRARY_PATH LD_PRELOAD
before=\$(pidof camera_service)
cat /proc/sys/kernel/random/boot_id
test ! -e /vendor/lib64/$vdi
if test -z \"$launcher\"; then timeout -k 1 15 ./probe $mode; fi
$run_driver
test ! -e /vendor/lib64/$vdi
test \"\$before\" = \"\$(pidof camera_service)\"
echo CLEAN" | tee "$out/host.log"
grep -qx 'DRIVER_OK cameras=2 released=1' "$out/host.log"
if [[ $driver != driver ]]; then
    grep -qx 'driver_source=synthetic' "$out/host.log"
    grep -qx 'driver_config_rc=0 worker_ok=1' "$out/host.log"
    test "$(grep -cx 'dispatch=4 rc=0' "$out/host.log")" = 2
    for id in lcam001 lcam002; do
        grep -qx "driver_config=$id stream=1 size=640x480 max=4 released=1 closed=1" "$out/host.log"
    done
fi
if [[ $driver == driver-repeat ]]; then
    test "$(grep -cx 'driver_command=9 rc=0' "$out/host.log")" = 1
    for row in '0 capture=11 frames=3' '0 capture=12 frames=5' '1 capture=11 frames=8'; do
        grep -qx "driver_repeat_end=$row rc=0" "$out/host.log"
    done
    for id in 0 1; do
        grep -qx "driver_synthetic_repeat=$id surface_events=8 returned=8 detached=1" "$out/host.log"
    done
fi
if [[ $driver == driver-capture ]]; then
    test "$(grep -cx 'driver_command=8 rc=0' "$out/host.log")" = 2
    for id in 0 1; do
        grep -qx "driver_capture=$id callbacks=3 surface_events=1 nv21=matched returned=1 detached=1" "$out/host.log"
    done
fi
if [[ -n $launcher ]]; then
    python3 -B "$(dirname "$0")/check_ipc.py" "$out/host.log"
    exit 0
fi
grep -qx 'callbacks=replaced released=2 unsolicited=0' "$out/host.log"
grep -qx 'VDI_OK version=1 cameras=2 closed=1' "$out/host.log"
grep -qx CLEAN "$out/host.log"
if [[ $mode == synthetic* ]]; then
    grep -qx 'source=synthetic' "$out/host.log"
    grep -qx 'bridge worker_reaped=1' "$out/host.log"
    grep -qx "queue_binding=0 mode=attach frames=$frames" "$out/host.log"
    grep -qx "queue_binding=1 mode=create frames=$frames" "$out/host.log"
    for id in 0 1; do
        grep -Eq "^mode_setting=$id bytes=[1-9][0-9]* rejected=2$" "$out/host.log"
        grep -qx "queue_format=$id graphic=$graphic" "$out/host.log"
        test "$(grep -c "^bridge queued=$id " "$out/host.log")" = "$frames"
        for ((i=0; i<frames; ++i)); do
            grep -qx "bridge queued=$id count=1 timestamp_ns=$((1000000000 + id * frames + i)) returned=1" "$out/host.log"
        done
        grep -qx "bridge configured=$id stream=1 size=640x480 max=4 released=1" "$out/host.log"
    done
fi
if [[ $mode == synthetic-repeat ]]; then
    for id in 0 1; do
        grep -qx "timestamp_results=$id count=8 disabled=1" "$out/host.log"
    done
    grep -qx 'surface_events=8 shutter=off' "$out/host.log"
    test "$(grep -c '^repeat_settings=.* mute_rejected=1$' "$out/host.log")" = 2
    test "$(grep -c '^repeat_' "$out/host.log")" = 6
    grep -qx 'repeat_cancel=0 capture=11 after=3' "$out/host.log"
    grep -qx 'repeat_ended=0 capture=11 count=3' "$out/host.log"
    grep -qx 'repeat_ended=0 capture=12 count=5' "$out/host.log"
    grep -qx 'repeat_ended=1 capture=11 count=8' "$out/host.log"
fi
