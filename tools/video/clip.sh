#!/bin/bash
# Silent 24-second SDR clip. Each group of four seconds has a distinct background.
set -euo pipefail
out=${1:?new clip path}
border=''
if [[ ${2:-} == --border ]]; then
  border=',drawbox=x=0:y=0:w=iw:h=ih:c=white:t=24'
fi
ffmpeg -nostdin -v error -n -f lavfi -i 'color=c=red:s=1920x1080:r=30:d=24' \
  -f lavfi -i 'testsrc2=size=640x360:rate=30:duration=24' -an \
  -filter_complex "[0:v]drawbox=c=lime:t=fill:enable='between(t,4,8)',drawbox=c=blue:t=fill:enable='between(t,8,12)',drawbox=c=yellow:t=fill:enable='between(t,12,16)',drawbox=c=magenta:t=fill:enable='between(t,16,20)',drawbox=c=cyan:t=fill:enable='gte(t,20)'[bg];[bg][1:v]overlay=640:360$border" \
  -c:v libx264 -preset veryfast -threads 4 -pix_fmt yuv420p -g 30 -bf 2 -crf 23 -movflags +faststart "$out"
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,duration,r_frame_rate -of csv "$out"
