#!/bin/bash
# Read the panel selector only. No storage proxy, TA, input or fingerprint device.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
work=${2:?build-display output directory}
mode=${3:-display}
[[ $mode == display || $mode == panel || $mode == hdi || $mode == bind || $mode == host || $mode == pair ]]
phone() { hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
python3 - "$work/storage.tar" <<'CHECK'
import re, sys, tarfile
with tarfile.open(sys.argv[1]) as archive:
    seen = set()
    for f in archive:
        if not f.isfile() or f.name in seen or not re.fullmatch(
                r'fp-display|goodix-display|linker64|SHA256SUMS|[a-zA-Z0-9_@.+-]+\.so', f.name):
            raise ValueError(f.name)
        seen.add(f.name)
    if not {'fp-display', 'goodix-display', 'linker64', 'SHA256SUMS', 'libgf_hal.so'} <= seen:
        raise ValueError('incomplete display stage')
CHECK
hash=$(shasum -a256 "$work/storage.tar" |cut -d' ' -f1)
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fpdisplay.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/fpdisplay\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f storage.tar *.so SHA256SUMS linker64 fp-display goodix-display fp-hdi fp-bind fp-host fp-client fp-pair && { test ! -d runtime || { rm -f runtime/*.so runtime/linker64 runtime/goodix-display && rmdir runtime; }; } && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hdc -t "$serial" file send "$work/storage.tar" "$dir/storage.tar"
extra=
before=
if [[ $mode == panel ]]; then
    before='snapshot() {
    backlight=/sys/class/backlight/panel0-backlight
    panel=/sys/devices/platform/exynos-drm/primary-panel
    state=$(cat "$backlight/state") || return 1
    case "$state" in "On: 1080x2400@"*) ;; *) echo "not active: $state" >&2; return 1;; esac
    op=$(cat "$panel/op_hz") || return 1
    hbm=$(cat "$backlight/hbm_mode") || return 1
    local_mode=$(cat "$backlight/local_hbm_mode") || return 1
    max_ms=$(cat "$backlight/local_hbm_max_timeout") || return 1
    delay=unavailable
    if test -f "$backlight/local_hbm_delay_frames"; then
        delay=$(cat "$backlight/local_hbm_delay_frames") || return 1
    fi
    test "$local_mode" = 0 && test "$max_ms" -gt 0 || return 1
    echo "kernel_refresh_hz=${state##*@} op_hz=$op hbm_mode=$hbm"
    echo "local_hbm_mode=$local_mode max_timeout_ms=$max_ms delay_frames=$delay"
}
initial=$(snapshot)
echo "$initial"
test "$(cat /sys/module/goodixfp/refcnt)" = 0'
    extra='final=$(snapshot)
test "$initial" = "$final"
test "$(cat /sys/module/goodixfp/refcnt)" = 0
echo PANEL_STABLE'
elif [[ $mode == hdi ]]; then
    while read -r expected path; do
        phone "sha256sum $path" |grep "^$expected "
    done <tools/fingerprint/hdi/system.sha256
    binary=$(shasum -a256 "$work/fp-hdi" |cut -d' ' -f1)
    hdc -t "$serial" file send "$work/fp-hdi" "$dir/fp-hdi"
    phone "sha256sum $dir/fp-hdi" |grep "^$binary "
    extra='chmod 700 fp-hdi
timeout 30 ./fp-hdi local
rc=0
timeout 10 ./fp-hdi discover || rc=$?
echo discovery_exit=$rc
test "$rc" = 0 || test "$rc" = 12'
elif [[ $mode == bind || $mode == host || $mode == pair ]]; then
    for list in vendor system bind; do
        while read -r expected path; do
            phone "sha256sum $path" </dev/null |grep -Fx "$expected  $path"
        done <"tools/fingerprint/hdi/$list.sha256"
    done
    binaries=(fp-bind panther-service.so panther-dispatch.so)
    if [[ $mode == host ]]; then binaries=(fp-host panther-host.so panther-dispatch.so); fi
    if [[ $mode == pair ]]; then
        binaries=(fp-host fp-pair fp-client panther-pair-host.so panther-pair-dispatch.so)
    fi
    for file in "${binaries[@]}"; do
        binary=$(shasum -a256 "$work/$file" |cut -d' ' -f1)
        hdc -t "$serial" file send "$work/$file" "$dir/$file"
        phone "sha256sum $dir/$file" |grep "^$binary "
    done
    if [[ $mode == host || $mode == pair ]]; then
        if [[ $mode == pair ]]; then
            extra='mv panther-pair-host.so panther-host.so
mv panther-pair-dispatch.so panther-dispatch.so
chown 0:0 fp-pair fp-client
chmod 700 fp-pair fp-client
'
        fi
        extra+='mkdir runtime
mv *.so linker64 goodix-display runtime/
mv runtime/panther-host.so runtime/panther-dispatch.so .
chown 0:1000 runtime
chmod 750 runtime
chown 0:1115 . panther-host.so panther-dispatch.so
chmod 550 panther-host.so panther-dispatch.so
chown 0:0 fp-host
chmod 700 fp-host
bootstrap=./fp-host
argument=bind'
        if [[ $mode == pair ]]; then
            extra+='
bootstrap=./fp-pair
argument=pair'
        fi
    else
        extra='chown 0:0 fp-bind panther-service.so panther-dispatch.so
chmod 700 fp-bind panther-service.so panther-dispatch.so
bootstrap=./fp-bind
argument=bind'
    fi
    extra+='
service=/vendor/lib64/libfingerprint_auth_interface_service_2.0.z.so
before=$(sha256sum "$service")
test "$(cat /sys/module/goodixfp/refcnt)" = 0
rc=0
timeout -k 1 55 "$bootstrap" "$argument" || rc=$?
echo bind_exit=$rc
test "$before" = "$(sha256sum "$service")"
test "$(cat /sys/module/goodixfp/refcnt)" = 0
echo system_unchanged=1
test "$rc" = 0'
fi
phone "set -eu
cd $dir
sha256sum storage.tar |grep '^$hash '
tar xf storage.tar
sha256sum -cs SHA256SUMS
chown 0:1000 . *.so linker64 goodix-display
chmod 750 . linker64 goodix-display
chmod 640 *.so
chmod 700 fp-display
cat /proc/sys/kernel/random/boot_id
unset LD_PRELOAD LD_LIBRARY_PATH
$before
timeout 30 ./fp-display
$extra
echo DISPLAY_OK" |tee "$work/display.log"
grep -qx 'hal_display_type=7' "$work/display.log"
grep -qx 'static_config display_type=7 x=540 y=1713 radius_px=100' "$work/display.log"
grep -qx DISPLAY_OK "$work/display.log"
if [[ $mode == hdi ]]; then
    grep -qx FP_HDI_LOCAL_PROPERTY_OK "$work/display.log"
    grep -qx 'remote=0 version_rc=0 version=2.0' "$work/display.log"
    test "$(grep -c '^sensorInfo=' "$work/display.log")" = 2
    test "$(grep '^sensorInfo=' "$work/display.log" |sort -u |wc -l)" -eq 1
    if grep -qx discovery_exit=0 "$work/display.log"; then
        grep -qx FP_HDI_DISCOVERED "$work/display.log"
    else
        grep -qx discovery_exit=12 "$work/display.log"
        echo 'Remote HDI not confirmed' >&2
        exit 12
    fi
fi
if [[ $mode == host || $mode == pair ]]; then
    grep -Exq 'runtime_dir_open=-1 dir_errno=(1|13) runtime_file_open=-1 file_errno=(1|2|13) caps=0' "$work/display.log"
    grep -Fxq 'host_uid=1115 host_gid=1115 groups=0 runtime_access=denied' "$work/display.log"
    grep -Fxq 'selector_sent=1 host_status=0' "$work/display.log"
fi
if [[ $mode == bind || $mode == host || $mode == pair ]]; then
    for marker in 'bind_rc=0 stage=2' 'list_rc=0 stage=3' 'property_rc=0 stage=4' \
        'driver_released=1' 'private_mount_released=1 rc=0' 'FP_BIND_PROPERTY_OK' \
        'bind_exit=0' 'system_unchanged=1'; do
        grep -Fxq "$marker" "$work/display.log"
    done
    test "$(grep -c '^sensorInfo=' "$work/display.log")" = 2
    test "$(grep '^sensorInfo=' "$work/display.log" |sort -u |wc -l)" -eq 1
fi
if [[ $mode == pair ]]; then
    python3 tools/fingerprint/hdi/check_pair.py "$work/display.log"
fi

if [[ $mode == panel ]]; then
    grep -Fxq PANEL_STABLE "$work/display.log"
    grep -Exq 'goodix_refresh_hz=[1-9][0-9]* op_hz=[1-9][0-9]* hbm_mode=[0-9]+' "$work/display.log"
    test "$(grep ^goodix_refresh_hz= "$work/display.log")" = \
        "$(sed -n 's/^kernel_refresh_hz=/goodix_refresh_hz=/p' "$work/display.log")"
fi
