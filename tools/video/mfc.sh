#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?USB serial}
out=${2:?new directory}
mkdir "$out"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
"$sdk/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    -std=c++17 -Wall -Wextra -Werror -O2 -Iports/phone/fcodec tools/video/mfc.cpp \
    -lnative_media_avsource -lnative_media_avdemuxer -lnative_media_core -lnative_media_codecbase -o "$out/probe"
files=(probe)
if [[ ${MFC_NATIVE:-0} == 1 ]]; then
    case ${MFC_CODEC:-hevc} in
        hevc) mode=native ;;
        avc) mode=native-avc ;;
        *) exit 2 ;;
    esac
    cp "$out/../${MFC_CODEC:-hevc}.mp4" "$out/input.mp4"
    files+=(input.mp4)
else
    files+=(stream sizes)
    ffmpeg -nostdin -v error -i "$out/../hevc.mp4" -map 0:v:0 -c copy -bsf:v hevc_mp4toannexb -f hevc "$out/stream"
    ffprobe -v error -f hevc -show_entries packet=size -of csv=p=0 "$out/stream" >"$out/sizes"
    test "$(grep -c '^[0-9][0-9]*$' "$out/sizes")" = 720
    mode=''
    if [[ ${MFC_RESUME:-0} == 1 ]]; then
        python3 tools/video/hevc_packets.py "$out/../hevc.mp4" "$out/sizes"
        mode=resume
    fi
fi
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'grep "num_inst:" /sys/kernel/debug/mfc/mfc_info'|grep 'num_inst: 0,'
dir=$(phone 'mktemp -d /data/local/tmp/mfc.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/mfc\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/input.mp4 $dir/probe $dir/sizes $dir/stream $dir/frames; rmdir $dir"' EXIT
for f in "${files[@]}"; do
    hdc -t "$target" file send "$out/$f" "$dir/$f"
    phone "sha256sum $dir/$f"|grep -F "$(LC_ALL=C shasum -a 256 "$out/$f"|cut -d' ' -f1)"
done
phone "cd $dir && chmod 700 probe || exit 1
grep 'MFC-0$' /proc/interrupts
./probe $mode >frames &
p=\$!
for i in \$(seq 1 100); do
    grep 'DEC Normal' /sys/kernel/debug/mfc/mfc_info && break
    kill -0 \$p 2>/dev/null || break
    sleep 0.04
done
wait \$p
echo rc=\$?
cat frames; unlink frames
grep 'MFC-0$' /proc/interrupts
grep 'num_inst:' /sys/kernel/debug/mfc/mfc_info" >"$out/run.log"
grep -Ev '^(frame|stamp) ' "$out/run.log"
grep -qx rc=0 "$out/run.log"
