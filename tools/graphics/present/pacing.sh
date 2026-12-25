#!/bin/bash
# Run from repo root. Use a freshly signed DevProbe PACE_PROBE build.
set -euo pipefail
serial=${1:?panther serial}
hap=${2:?signed HAP}
d=${3:?new result directory}
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'hidumper -s PowerManagerService -a "-s"' |grep 'Current State: SLEEP'
bundles=$(phone 'bm dump -a')
[[ "$bundles" == *com.ohos.launcher* && "$bundles" != *org.panther.devprobe* ]]
case ${PACE_COMPARE:-vsync} in
    priority|priority-reverse) trial=hlgNice; export PACE_PANEL=1 PACE_SAMPLE=1 ;;
    mask|mask-reverse) trial=hlgMask; export PACE_PANEL=1 PACE_SAMPLE=1 ;;
    inheritance) trial=hlgNice; export PACE_SUBMIT=1 PACE_PANEL=1 PACE_SAMPLE=1; PACE_COMPARE=priority ;;
    submit) trial=hlg; export PACE_SUBMIT=1 PACE_PANEL=1 PACE_SAMPLE=1 ;;
    depth) trial=hlg3 ;;
    vsync) trial=hlgNext ;;
    acquire) trial=hlgAcquire ;;
    gpu) trial=hlg400; [[ ${PACE_SAMPLE:-1} == 1 ]] || exit 2 ;;
    *) exit 2 ;;
esac
mkdir "$d"
LC_ALL=C shasum -a 256 "$hap" |tee "$d/hap.sha256"
phone 'cat /proc/sys/kernel/random/boot_id; pidof render_service; pidof com.ohos.launcher; cat /sys/devices/platform/28000000.mali/time_in_state' >"$d/before.log"
hdc -t "$serial" install "$hap" |tee "$d/install.log"
grep -q 'install bundle successfully' "$d/install.log"
cleanup() {
    phone 'aa force-stop org.panther.devprobe; power-shell suspend'
    hdc -t "$serial" uninstall org.panther.devprobe |tee "$d/remove.log"
    grep -q 'uninstall bundle successfully' "$d/remove.log"
    phone 'cat /proc/sys/kernel/random/boot_id; pidof render_service; pidof com.ohos.launcher; cat /sys/devices/platform/28000000.mali/time_in_state' >"$d/after.log"
    diff <(head -3 "$d/before.log") <(head -3 "$d/after.log")
}
trap cleanup EXIT
export PACE_SAMPLE=${PACE_SAMPLE:-1}
runs=(1-steady-hlg 2-wake-"$trial" 3-steady-"$trial" 4-wake-hlg \
           5-wake-hlg 6-steady-"$trial" 7-wake-"$trial" 8-steady-hlg)
if [[ ${PACE_COMPARE:-vsync} == priority-reverse ]]; then
    runs=(1-steady-hlgNice 2-wake-hlg 3-steady-hlg 4-wake-hlgNice
          5-wake-hlgNice 6-steady-hlg 7-wake-hlg 8-steady-hlgNice)
    PACE_COMPARE=priority
fi
if [[ ${PACE_COMPARE:-vsync} == mask-reverse ]]; then
    runs=(1-steady-hlgMask 2-wake-hlg 3-steady-hlg 4-wake-hlgMask
          5-wake-hlgMask 6-steady-hlg 7-wake-hlg 8-steady-hlgMask)
    PACE_COMPARE=mask
fi
if [[ ${PACE_COMPARE:-vsync} == submit ]]; then
    runs=(1-steady-hlg 2-wake-hlg 3-wake-hlg 4-steady-hlg)
fi
for run in "${runs[@]}"; do
    IFS=- read -r index mode space <<< "$run"
    export PACE_FLOOR=202000
    if [[ "$space" == hlg400 ]]; then
        export PACE_FLOOR=400000
        space=hlg
    fi
    if [[ ${PACE_COMPARE:-vsync} == priority ]]; then
        export PACE_PRIORITY=120
        if [[ "$space" == hlgNice ]]; then
            export PACE_PRIORITY=110
            space=hlg
        fi
    fi
    if [[ ${PACE_COMPARE:-vsync} == mask ]]; then
        export PACE_MASK=ff
        if [[ "$space" == hlgMask ]]; then
            export PACE_MASK=3f
            space=hlg
        fi
    fi
    images=4
    if [[ "$space" == hlg3 ]]; then images=3; fi
    echo "$run"
    bash tools/graphics/present/capture.sh "$serial" "$d/$run" "$mode" 64 "$images" "$space" >"$d/$run.log" 2>&1
    if [[ ${PACE_COMPARE:-vsync} == priority ]]; then
        grep -q '^PRIORITY_RESTORED ' "$d/$run/render.log"
    fi
    if [[ ${PACE_COMPARE:-vsync} == mask ]]; then
        grep -q '^MASK_RESTORED ' "$d/$run/render.log"
    fi
    test "$(grep -c 'DevPace: early=' "$d/$run/render.log")" = 24
    grep 'DevHDR: last' "$d/$run/render.log"
done
