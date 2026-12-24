set -eu
chmod 700 "$dir/render"
p=$(pidof audio_host)
fd=$(ls -l /proc/$p/fd | sed -nE 's@.* ([0-9]+) -> /dev/snd/pcmC0D5p$@\1@p')
case "$fd" in ''|*[!0-9]*) exit 2;; esac
cd /sys/kernel/tracing/instances
instance=${dir##*/}
mkdir "$instance"
trap 'cd /sys/kernel/tracing/instances; echo 0 > "$instance/tracing_on"; rmdir "$instance"' EXIT
cd "$instance"
echo 0 > tracing_on
echo 512 > buffer_size_kb
ls /proc/$p/task > set_event_pid
for ev in sys_enter sys_exit; do
    echo "id == 29" > events/raw_syscalls/$ev/filter
    echo 1 > events/raw_syscalls/$ev/enable
done
for phase in idle active; do
    printf 'phase %s %x\n' "$phase" "$fd"
    echo > trace
    echo 1 > tracing_on
    if test "$phase" = active; then "$dir/render"; sleep 1; else sleep 6; fi
    echo 0 > tracing_on
    test "$p" = "$(pidof audio_host)"
    test "$(readlink /proc/$p/fd/$fd)" = /dev/snd/pcmC0D5p
    head -4 trace
    grep -E 'sys_(enter|exit): NR 29 ' trace |sed -E 's/,[^,]+,[^,]+,[^,]+,[^,]+\)$//'
done
echo COMPLETE
