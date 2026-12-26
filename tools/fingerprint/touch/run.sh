#!/bin/bash
# No event reads, no configuration, no power-state changes. Keep the panel asleep.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
work=${2:?touch build directory}
mode=${3:-version}
[[ $mode == version || $mode == status ]] || exit 2
exe=fth-$mode
phone() { hdc -t "$serial" shell "$1" | tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
module=/vendor/modules/fps_touch_handler.ko
phone "sha256sum $module" |grep -Fx "89aade10b1993a93eab3c38f41a3e2fade5b3b314ae5a75d2594acf0e22fdb06  $module"
phone "$(cat tools/fingerprint/paths-device.sh)" >"$work/paths.log"
grep -Fxq 'fth_bound=1' "$work/paths.log"
grep -Fxq 'fth_eligible=1' "$work/paths.log"
grep -Fxq 'dt.status=okay' "$work/paths.log"
grep -Fxq 'dt.compatible=google,fps-touch-handler' "$work/paths.log"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fthversion.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/fthversion\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f $exe && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hash=$(shasum -a256 "$work/$exe" |cut -d' ' -f1)
hdc -t "$serial" file send "$work/$exe" "$dir/$exe"
phone "sha256sum $dir/$exe" |grep "^$hash "
phone "cd $dir || exit 1
mode=$mode
$(cat <<'DEVICE'
set -eu
test "$(id -u)" = 0
test -c /dev/fth_fd
test "$(cat /sys/module/fps_touch_handler/initstate)" = live
check_idle() {
    test "$(cat /sys/module/fps_touch_handler/refcnt)" = 0
    test "$(cat /sys/module/goodixfp/refcnt)" = 0
    test "$(cat /sys/class/backlight/panel0-backlight/local_hbm_mode)" = 0
    test "$(cat /sys/class/backlight/panel0-backlight/state)" = Off
}
check_idle
chmod 700 "fth-$mode"
unset LD_PRELOAD LD_LIBRARY_PATH
rc=0
timeout -k 1 5 "./fth-$mode" "$mode" || rc=$?
check_idle
echo refs_released=1
test "$rc" = 0
echo QUERY_DONE
DEVICE
)" |tee "$work/live.log"
grep -Fxq 'fth_query_rc=0 errno=0 version=7' "$work/live.log"
grep -Fxq 'cp3a_default_region=440,1613,640,1813 scale=1' "$work/live.log"
grep -Fxq FTH_VERSION_OK "$work/live.log"
grep -Fxq refs_released=1 "$work/live.log"
grep -Fxq QUERY_DONE "$work/live.log"
if [[ $mode == status ]]; then
    grep -Fxq 'fth_status_rc=0 input_connected=1' "$work/live.log"
    grep -Fxq FTH_STATUS_OK "$work/live.log"
fi
