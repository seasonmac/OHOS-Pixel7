set -eu
# Run via hdc shell sh on a test device with the launcher visible.
out="${1:?absolute trace output path}"
case "$out" in /data/local/tmp/*) ;; *) exit 2;; esac
test ! -e "$out"
inst=/sys/kernel/tracing/instances/panther_gpu_$$
stats(){
 for v in frame_done_count underrun_cnt ecc_cnt idma_err_cnt; do
  echo "$v $(cat /sys/kernel/debug/dri/0/crtc-0/$v)"
 done
 pid=$(pidof render_service)
 echo "composer=$(pidof composer_host)"
 echo "rs=$pid fds=$(ls /proc/$pid/fd|wc -l) fences=$(ls -l /proc/$pid/fd |grep -c sync_file)"
}
stats
mkdir "$inst"
trap 'echo 0 >"$inst/tracing_on";cd /;rmdir "$inst"' EXIT
cd "$inst"
echo 0 > tracing_on
echo 512 > buffer_size_kb
for ev in dma_fence_wait_start dma_fence_wait_end dma_fence_signaled dma_fence_enable_signal;do
 echo 1 > "events/dma_fence/$ev/enable"
done
echo 1 > tracing_on
power-shell wakeup
sleep 1
aa start -a com.ohos.launcher.MainAbility -b com.ohos.launcher
sleep 1
for i in 1 2 3;do
 uinput -T -m 850 1500 170 1500 350
 sleep 0.5
 uinput -T -m 170 1500 850 1500 350
 sleep 0.5
done
echo 0 > tracing_on
cat trace > "$out"
stats
hidumper -s RenderService -a "gles"
