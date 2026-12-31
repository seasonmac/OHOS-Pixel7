#!/bin/bash
# Run from repo root after cadence-build.sh. Start with panther asleep in 90 Hz mode.
set -euo pipefail
target=${1:?serial}
out=${2:?new directory}
trace=${COMPOSER_TRACE:-0}
[[ $trace == 0 || $trace == 1 || $trace == 2 || $trace == 3 ]] || exit 2
runs="a90 b60 c90"
case ${COMPOSER_AFFINITY_AB:-0} in
    0) ;;
    1) [[ $trace == 2 ]] || exit 2; runs="a90 b90 c90" ;;
    *) exit 2 ;;
esac
case ${SENDER_NICE_AB:-0} in
    0) ;;
    1) [[ $trace == 3 ]] || exit 2; runs="a90 b90 c90" ;;
    *) exit 2 ;;
esac
if [[ ${LAUNCHER_MASK:-0} == 1 ]]; then
    [[ $trace == 0 && ${LAUNCHER_PRIORITY:-0} == 0 ]] || exit 2
    runs="a90 n90 m90 c90"
elif [[ ${LAUNCHER_PRIORITY:-0} == 1 ]]; then
    [[ $trace == 0 ]] || exit 2
    runs="a90 n90 m90 c90"
fi
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
phone 'param get ohos.boot.hardware' |grep -Eq '^panther *$'
bin=out/p1-live/mode
hash=$(LC_ALL=C shasum -a 256 "$bin" | cut -d' ' -f1)
dir=$(phone 'mktemp -d /data/local/tmp/launcher.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/launcher\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/mode; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/mode" >/dev/null
phone "chmod 700 $dir/mode && sha256sum $dir/mode"|grep -q "^$hash "
for run in $runs; do
    prefix=''
    suffix=''
    if [[ ${LAUNCHER_MASK:-0} == 1 ]]; then
        target_mask=ff
        if [[ $run == n90 || $run == m90 ]]; then target_mask=3f; fi
        prefix="set -eu
target_mask=$target_mask
$(cat tools/graphics/present/affinity-device.sh)
("
        suffix=")
check_masks || exit 1
echo MASK_END \$host \$target_mask \$threads"
    elif [[ ${LAUNCHER_PRIORITY:-0} == 1 ]]; then
        target_prio=120
        if [[ $run == n90 || $run == m90 ]]; then target_prio=110; fi
        prefix="set -eu
target_prio=$target_prio
$(cat tools/graphics/present/priority-device.sh)
("
        suffix=")
priority_is $target_prio || exit 1
echo PRIORITY_END $target_prio"
    fi
    phone "$prefix
dir=$dir
hz=${run:1}
trace=$trace
trial=$run
nice_ab=${SENDER_NICE_AB:-0}
$(cat tools/graphics/launcher-trace.sh)
$(cat tools/graphics/launcher-device.sh)
$suffix" >"$out/$run.log"
    if [[ ${LAUNCHER_PRIORITY:-0} == 1 ]]; then
        grep -q '^PRIORITY_RESTORED ' "$out/$run.log"
    fi
    if [[ ${LAUNCHER_MASK:-0} == 1 ]]; then
        grep -q '^MASK_RESTORED ' "$out/$run.log"
    fi
    if [[ $trace != 0 ]]; then
        grep -qx TRACECLOSED "$out/$run.log"
    fi
    if [[ $run == b90 && $trace == 2 ]]; then grep -qx AFFINITY_RESTORED "$out/$run.log"; fi
    if [[ ${SENDER_NICE_AB:-0} == 1 ]]; then grep -qx NICE_RESTORED "$out/$run.log"; fi
    grep -qx DONE "$out/$run.log"
    grep -qx 'RESTORED 90' "$out/$run.log"
    phone 'power-shell dump -a'|grep 'Current State: SLEEP'
done
