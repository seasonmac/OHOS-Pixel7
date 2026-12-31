#!/bin/bash
# Select a client only in the private process environment of the silent test.
set -euo pipefail
serial=${1:?USB serial}
lib=libaudio_stream_client.z.so
candidate=${2:?verified stripped library}
out=${3:?new log directory}
stock=302a9f69ce5361ed3fdae1801ee78857746c3fe35d0ec8bdd9da9f69395737bd
trial=938df36741e8852ba61bf5b28d20c0c36f20f9bf37a3e76ae01214a8920e4fbb
phone() { hdc -t "$serial" shell "$1"; }
hash() { LC_ALL=C shasum -a256 "$1" |cut -d' ' -f1; }
test "$(hash "$candidate")" = "$trial"
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected" {ok=1} END {exit !ok}'
phone 'param get ohos.boot.hardware' |grep -Eq '^panther *$'
phone "sha256sum /system/lib64/platformsdk/$lib" |grep "^$stock "
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2 \
    -DSTOP_PROBE tools/audio/render.c -lohaudio -o "$out/stop"
sh tools/audio/routes.sh "$serial" >"$out/idle"
for side in '' 'R '; do
    grep -Eq "^[0-9]+ ${side}AMP Enable = 0$" "$out/idle"
    grep -Eq "^[0-9]+ ${side}DSP1 Firmware = Protection$" "$out/idle"
done
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/stop.XXXXXXXX' |tr -d '\r')
[[ $dir =~ ^/data/local/tmp/stop\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { test ! -f trace.sh || unlink trace.sh; unlink stop; unlink $lib; cd /; rmdir $dir; }"' EXIT
hdc -t "$serial" file send "$candidate" "$dir/$lib"
hdc -t "$serial" file send "$out/stop" "$dir/stop"
phone "sha256sum $dir/$lib" |grep "^$trial "
phone "sha256sum $dir/stop" |grep "^$(hash "$out/stop") "
phone "chmod 700 $dir/stop"
command="$dir/stop"
if [[ ${STOP_TRACE:-0} == 1 ]]; then
    hdc -t "$serial" file send tools/audio/stop-trace.sh "$dir/trace.sh"
    phone "sha256sum $dir/trace.sh" |grep "^$(hash tools/audio/stop-trace.sh) "
    command="sh $dir/trace.sh $dir/stop"
fi
for run in 1-guarded-pause 2-stock-pause 3-stock-direct 4-guarded-direct 5-guarded-direct 6-stock-direct 7-stock-pause 8-guarded-pause; do
    path=/system/lib64/platformsdk
    if [[ $run == *-guarded-* ]]; then path=$dir; fi
    phone "cat /proc/sys/kernel/random/boot_id; pidof audio_host audio_server
        LD_LIBRARY_PATH=$path $command $path/$lib ${run##*-} && echo RELEASED
        sleep 1; pidof audio_host audio_server" >"$out/$run.log"
    tail -5 "$out/$run.log"
    grep -qx RELEASED "$out/$run.log"
    pid=$(sed -nE 's/^pid=([0-9]+)$/\1/p' "$out/$run.log")
    [[ $pid =~ ^[0-9]+$ ]]
    phone "hilog -x -P $pid |grep -E '\[(DrainAudioStreamInner|StopAudioStream|PauseAudioStream)\]'" >>"$out/$run.log"
done
phone "sha256sum /system/lib64/platformsdk/$lib" |grep "^$stock "
if [[ ${STOP_TRACE:-0} == 1 ]]; then
    python3 tools/audio/stop.py "$out" --trace
else
    python3 tools/audio/stop.py "$out"
fi
