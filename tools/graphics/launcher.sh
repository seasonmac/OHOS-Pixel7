#!/bin/bash
# Run from repo root after cadence-build.sh. Start with panther asleep in 90 Hz mode.
set -euo pipefail
target=${1:?serial}
out=${2:?new directory}
trace=${COMPOSER_TRACE:-0}
[[ $trace == 0 || $trace == 1 || $trace == 2 ]] || exit 2
runs="a90 b60 c90"
case ${COMPOSER_AFFINITY_AB:-0} in
    0) ;;
    1) [[ $trace == 2 ]] || exit 2; runs="a90 b90 c90" ;;
    *) exit 2 ;;
esac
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
    phone "dir=$dir
hz=${run:1}
trace=$trace
trial=$run
$(cat tools/graphics/launcher-trace.sh)
$(cat tools/graphics/launcher-device.sh)" >"$out/$run.log"
    if [[ $trace != 0 ]]; then
        grep -qx TRACECLOSED "$out/$run.log"
    fi
    if [[ $run == b90 ]]; then grep -qx AFFINITY_RESTORED "$out/$run.log"; fi
    grep -qx DONE "$out/$run.log"
    grep -qx 'RESTORED 90' "$out/$run.log"
    phone 'power-shell dump -a'|grep 'Current State: SLEEP'
done
