#!/bin/bash
# Run one or more HLG or swipe SDR trials with the signed PACE_PROBE HAP.
set -euo pipefail
serial=${1:?serial}
hap=${2:?signed HAP}
out=${3:?new result directory}
shift 3
(( $# > 0 )) || exit 2
for run; do [[ $run =~ ^((steady|wake)-(hlg|hlg3|hlg5)|swipe-(37|64))$ ]] || exit 2; done
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'hidumper -s PowerManagerService -a "-s"' |grep 'Current State: SLEEP'
bundles=$(phone 'bm dump -a')
[[ "$bundles" == *com.ohos.launcher* && "$bundles" != *org.panther.devprobe* ]]
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
src=tools/graphics/present
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Werror "$src/queue_trace.c" -o "$out/filter"
if [[ ${RENDER_PROFILE:-0} == 1 ]]; then
    [[ ${RENDER_SCHED:-0} == 1 ]] || exit 2
    phone 'sha256sum /system/lib/ld-musl-aarch64.so.1 /system/lib64/libskia_canvaskit.z.so' >"$out/libraries.sha256"
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -O2 -Wall -Werror "$src/render_sample.c" -o "$out/sampler"
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/queuetrace.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/queuetrace\.[a-zA-Z0-9]{8}$ ]]
installed=0
cleanup() {
    phone "cd $dir && { unlink filter; test ! -f sampler || unlink sampler; test ! -f profile || unlink profile; test ! -f filtered || unlink filtered; cd /; rmdir $dir; }"
    if [[ $installed == 1 ]]; then
        phone 'aa force-stop org.panther.devprobe; power-shell suspend'
        hdc -t "$serial" uninstall org.panther.devprobe |tee "$out/remove.log"
        grep -q 'uninstall bundle successfully' "$out/remove.log"
    fi
}
trap cleanup EXIT
hdc -t "$serial" file send "$out/filter" "$dir/filter"
phone "chmod 700 $dir/filter && sha256sum $dir/filter" |grep -F "$(LC_ALL=C shasum -a256 "$out/filter"|cut -d' ' -f1)"
if [[ ${RENDER_PROFILE:-0} == 1 ]]; then
    hdc -t "$serial" file send "$out/sampler" "$dir/sampler"
    phone "chmod 700 $dir/sampler && sha256sum $dir/sampler" |grep -F "$(LC_ALL=C shasum -a256 "$out/sampler"|cut -d' ' -f1)"
fi
LC_ALL=C shasum -a256 "$hap" >"$out/hap.sha256"
hdc -t "$serial" install "$hap" |tee "$out/install.log"
grep -q 'install bundle successfully' "$out/install.log"
installed=1
export PACE_PANEL=1 PACE_SAMPLE=1 PACE_FLOOR=202000 QUEUE_TRACE_DIR=$dir
i=0
for run; do
    i=$((i+1))
    x="$out/$i-$run"
    images=4
    if [[ "$run" = *hlg3 ]]; then images=3; fi
    if [[ "$run" = *hlg5 ]]; then images=5; fi
    fmt=64
    space=${run#*-}
    if [[ "$run" = swipe-* ]]; then fmt=$space; space=''; fi
    bash "$src/capture.sh" "$serial" "$x" "${run%-*}" "$fmt" "$images" "$space" >"$x.log" 2>&1
    grep '^QCOUNT ' "$x/render.log"
    grep '^QCLOSED ' "$x/render.log"
done
