#!/bin/bash
# Compare four runs of the dedicated silent 1080p30 test HAP.
set -euo pipefail
serial=${1:?panther serial}
hap=${2:?signed DevProbe AVC HAP}
out=${3:?new result directory}
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'power-shell dump -a' |grep 'Current State: SLEEP'
phone 'grep num_inst /sys/kernel/debug/mfc/mfc_info' |grep 'num_inst: 0,'
bundles=$(phone 'bm dump -a')
[[ "$bundles" == *com.ohos.launcher* && "$bundles" != *org.panther.devprobe* ]]
mkdir "$out"
LC_ALL=C shasum -a 256 "$hap" >"$out/hap.sha256"
hdc -t "$serial" install "$hap" |tee "$out/install.log"
grep -q 'install bundle successfully' "$out/install.log"
cleanup() {
    phone 'aa force-stop org.panther.devprobe; power-shell suspend'
    hdc -t "$serial" uninstall org.panther.devprobe |tee "$out/remove.log"
    grep -q 'uninstall bundle successfully' "$out/remove.log"
}
trap cleanup EXIT
for trial in 1-120 2-110 3-110 4-120; do
    d="$out/$trial"
    mkdir "$d"
    phone 'power-shell wakeup; sleep 1; aa start -b org.panther.devprobe -a EntryAbility --ps probe video; sleep 2'
    dir=$(phone 'umask 077; mktemp -d /data/local/tmp/vprio.XXXXXXXX'|tr -d '\r')
    [[ "$dir" =~ ^/data/local/tmp/vprio\.[a-zA-Z0-9]{8}$ ]]
    (
        trap 'phone "cd $dir && { for f in start.jpeg end.jpeg; do test ! -f \$f || unlink \$f; done; cd /; rmdir $dir; }"' EXIT
        phone "cd $dir || exit 1
set -eu
target_prio=${trial#*-}
panel=1
floor=202000
$(cat tools/graphics/present/priority-device.sh)
$(cat tools/video/sample.sh)
sample start
$(cat tools/graphics/present/gpu-sample.sh)
sample end
priority_is \$target_prio || exit 1
echo PRIORITY_END \$target_prio" >"$d/render.log"
        grep -q '^PRIORITY_RESTORED ' "$d/render.log"
        for f in start end; do
            hdc -t "$serial" file recv "$dir/$f.jpeg" "$d/$f.jpeg" >/dev/null
        done
    )
    bash tools/video/release.sh "$serial" >"$d/release.log"
    echo "completed $trial"
done
