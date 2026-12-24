set -eu
trap 'aa force-stop org.panther.devprobe; power-shell suspend' EXIT
# Private trace instance. Count PCM write requests only; never export trace data.
pcm() (
    host=$(pidof audio_host)
    fd=$(ls -l /proc/$host/fd | sed -nE 's@.* ([0-9]+) -> /dev/snd/pcmC0D5p$@\1@p')
    case "$fd" in ''|*[!0-9]*) exit 2;; esac
    name=${PWD##*/}
    cd /sys/kernel/tracing/instances
    mkdir "$name"
    trap 'cd /sys/kernel/tracing/instances; echo 0 > "$name/tracing_on"; rmdir "$name"' EXIT
    cd "$name"
    echo 0 > tracing_on
    echo 512 > buffer_size_kb
    ls /proc/$host/task > set_event_pid
    echo "id == 29" > events/raw_syscalls/sys_enter/filter
    echo 1 > events/raw_syscalls/sys_enter/enable
    echo 1 > tracing_on
    sleep 1
    echo 0 > tracing_on
    test "$host" = "$(pidof audio_host)"
    test "$(readlink /proc/$host/fd/$fd)" = /dev/snd/pcmC0D5p
    hex=$(printf "%x" "$fd")
    count=$(grep -Ec "sys_enter: NR 29 \($hex, *40184150," trace || true)
    echo pcm "$1" "$count"
)
cat /proc/sys/kernel/random/boot_id
pcm idle
grep 'num_inst: 0,' /sys/kernel/debug/mfc/mfc_info
power-shell wakeup
sleep 1
aa start -a EntryAbility -b org.panther.devprobe
sleep 4.5
pcm active
p=$(pidof org.panther.devprobe)
echo pid=$p
window_ok() {
    test "$(pidof org.panther.devprobe)" = "$p"
    w=$(hidumper -s WindowManagerService -a '-a'|grep -E 'Focus window:|^devprobe0 ')
    id=$(echo "$w"|sed -nE "s/^devprobe0 +0 +$p +([0-9]+) .*/\1/p")
    test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$"
}
check() {
    window_ok || { sleep 0.4; window_ok || exit 1; }
    echo focused
    grep VmRSS /proc/$p/status
    echo "fd_count=$(ls /proc/$p/fd | wc -l) sync_files=$(ls -l /proc/$p/fd | grep -c 'sync_file' || true)"
    grep 'MFC-0$' /proc/interrupts
    grep 'DEC Normal' /sys/kernel/debug/mfc/mfc_info

}
check
hilog -x -P "$p" |grep -Ei 'SDL_OpenAudio|audio-->func_open|audio->SDL|OH_Audio|audio decoder|audio codec|AudioRenderer|failed to open.*audio|audio stream|avcodec_open|aac.*error' |cut -c1-200 |head -40 || true
./scan
check
sleep 3
hilog -x -P "$p" |grep -E 'GPUBlock |release failed|draw failed|fence timeout|acquire failed|DMA import failed|IJKClock: sink |LocalIJK (tick|state)=|OES swap=|OMX.Exynos.AVC.Decoder SetSurface|GPU=Mali-G710'
echo DONE
