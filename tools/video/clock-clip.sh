#!/bin/bash
# Add a 48 kHz all-zero PCM timeline and an optical frame code to the pinned AVC clip.
set -euo pipefail
src=${1:?edge.mp4}
out=${2:?new output}
test "$(LC_ALL=C shasum -a 256 "$src"|cut -d' ' -f1)" = 8f58b7a9c93527c2bba598f0550745e845999559874c094e95f94c718c4d9351
bars='drawbox=x=80:y=420:w=1760:h=240:c=black:t=fill,drawbox=x=1760:y=420:w=80:h=240:c=white:t=fill'
for i in {0..19}; do
    mask=$((1 << (i%10)))
    bars+=",drawbox=x=$((160+80*i)):y=420:w=80:h=240:c=white:t=fill:enable='eq(gt(bitand(n+1,$mask),0),$((1-i/10)))'"
done
ffmpeg -nostdin -v error -n -i "$src" -f s16le -ar 48000 -ac 2 -i /dev/zero \
    -vf "$bars" -t 24 -c:v libx264 -preset veryfast -threads 4 -pix_fmt yuv420p -g 30 -bf 2 -crf 23 \
    -c:a aac -b:a 128k -movflags +faststart "$out"
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,start_time,duration,r_frame_rate -of csv "$out"
python3 - "$out" <<'PY'
import subprocess, sys
pcm = subprocess.check_output(['ffmpeg','-v','error','-i',sys.argv[1],'-map','0:a','-f','s16le','-'])
if len(pcm) != 24*48000*4 or any(pcm):
    raise ValueError('expected exactly 24 seconds of digital silence')
PY
