#!/bin/bash
# All-zero OHAudio, original system client, no volume changes.
set -euo pipefail
serial=${1:?USB serial}
out=${2:?new output directory}
lib=/system/lib64/platformsdk/libaudio_stream_client.z.so
phone() { hdc -t "$serial" shell "$1"; }
hash() { LC_ALL=C shasum -a256 "$1" |cut -d' ' -f1; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected" {ok=1} END {exit !ok}'
phone 'param get ohos.boot.hardware' |grep -Eq '^panther *$'
phone "sha256sum $lib" |grep '^302a9f69ce5361ed3fdae1801ee78857746c3fe35d0ec8bdd9da9f69395737bd '
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
sh tools/audio/routes.sh "$serial" >"$out/idle"
for side in '' 'R '; do
    grep -Eq "^[0-9]+ ${side}AMP Enable = 0$" "$out/idle"
    grep -Eq "^[0-9]+ ${side}DSP1 Firmware = Protection$" "$out/idle"
done
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/tail.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/tail\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { for f in trace.sh stop; do test ! -f \$f || unlink \$f; done; cd /; rmdir $dir; }"' EXIT
hdc -t "$serial" file send tools/audio/stop-trace.sh "$dir/trace.sh"
phone "sha256sum $dir/trace.sh" |grep "^$(hash tools/audio/stop-trace.sh) "
run=0
for frames in 960 1024 4458 4458 1024 960; do
    run=$((run+1))
    log="$out/$run-$frames.log"
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2 \
        -DSTOP_PROBE -DTAIL_FRAMES="$frames" tools/audio/render.c -lohaudio -o "$out/stop-$frames"
    hdc -t "$serial" file send "$out/stop-$frames" "$dir/stop"
    phone "sha256sum $dir/stop" |grep "^$(hash "$out/stop-$frames") "
    phone "cat /proc/sys/kernel/random/boot_id; pidof audio_host audio_server
        chmod 700 $dir/stop && sh $dir/trace.sh $dir/stop $lib direct full && echo RELEASED
        sleep 1; pidof audio_host audio_server" >"$log"
    grep -qx RELEASED "$log"
    pid=$(sed -nE 's/^pid=([0-9]+)$/\1/p' "$log")
    [[ $pid =~ ^[0-9]+$ ]]
    phone "hilog -x -P $pid |grep -E '\[(DrainAudioStreamInner|StopAudioStream)\]'" >>"$log"
    grep -E '^final|^stopped' "$log"
done
python3 -m tools.audio.tail "$out"
