# Run in a device shell. Export only DPU event and buffer metadata.
set -eu
cd /sys/kernel/debug/dri/0/crtc-0
for i in $(seq 1 24); do
    echo SAMPLE "$i" $(cat frame_done_count)
    cat event |grep -E "ATOMIC_COMMIT|WIN: BUFFER|DECON_FRAMESTART|DECON_FRAMEDONE|CLEANUP_FB|PREPARE_FB"
    echo END "$i" $(cat frame_done_count)
    sleep .32
done
