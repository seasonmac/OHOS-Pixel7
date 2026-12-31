set -eu
changed=0
panel=${panel:-0}
rate=/sys/class/drm/card0-DSI-1/panel/refresh_rate
active() {
    test "$(cat "$rate")" = "$1" &&
        hidumper -s RenderService -a screen | grep -Fq "activeMode: 1080x2400, refreshRate=$1"
}
cleanup() {
    aa force-stop org.panther.devprobe || true
    if test "$changed" = 1; then
        ./mode 90 || true
        sleep 1
    fi
    if test "$panel" != 0 && active 90; then echo restored=90; fi
    power-shell suspend
}
trap cleanup EXIT
if test "$panel" != 0; then
    chmod 700 mode
    active 90 || exit 1
    hidumper -s RenderService -a screen | grep -Fq 'supportedMode[1]: 1080x2400, refreshRate=60'
fi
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
if test "$panel" = 60; then
    changed=1
    ./mode 60
    sleep 1
fi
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
    if test "$panel" != 0; then
        active "$panel" || exit 1
        echo active=$panel
        echo te=$(cat /sys/kernel/debug/dri/0/crtc-0/te_count) time=$(cut -d' ' -f1 /proc/uptime)
    fi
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
hilog -x -P "$p" |grep -E 'FramePath: |GPUBlock |release failed|draw failed|fence timeout|acquire failed|DMA import failed|IJKClock: (map|sink) |IjkPlayer onSeekComplete|LocalIJK (tick|state|seek)=|OES swap=|OMX.Exynos.AVC.Decoder SetSurface|GPU=Mali-G710'
echo DONE
