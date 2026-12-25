# Sourced inside the HDC shell. Only trace composer_host in an isolated instance.
traceinit() {
    host=$(pidof composer_host)
    test -n "$host"
    local path=/sys/kernel/tracing/instances/panther-$$
    mkdir "$path"
    trdir=$path
    echo 0 > "$trdir/tracing_on"
    echo local > "$trdir/trace_clock"
    grep -q '\[local\]' "$trdir/trace_clock"
    echo 512 > "$trdir/buffer_size_kb"
    for t in /proc/$host/task/*; do echo "${t##*/}"; done > "$trdir/set_event_pid"
    cat "$trdir/set_event_pid" | grep -wq "$host"
    for e in sys_enter sys_exit; do
        echo 'id == 29 || id == 73 || id == 115' > "$trdir/events/raw_syscalls/$e/filter"
        echo 1 > "$trdir/events/raw_syscalls/$e/enable"
    done
    for e in dma_fence_wait_start dma_fence_wait_end; do
        echo 1 > "$trdir/events/dma_fence/$e/enable"
    done
}
traceclose() {
    if test -n "${trdir:-}"; then
        echo 0 > "$trdir/tracing_on"
        rmdir "$trdir" && echo TRACECLOSED
    fi
}

tracebegin() {
    test "$(pidof composer_host)" = "$host"
    echo > "$trdir/trace"
    echo 1 > "$trdir/tracing_on"
}
traceend() {
    echo 0 > "$trdir/tracing_on"
    test "$(pidof composer_host)" = "$host"
    echo TRACECLOCK local
    echo TRACE "$host"
    # Retain TID, local timestamp, event ID and ioctl request only.
    # No pointers, fence payloads or application data in the exported trace.
    sed -nE '
        /^# entries-in-buffer/p
        s/^.*-([0-9]+) +\( *[0-9]+\) +\[[0-9]+\] +[^ ]+ +([0-9]+\.[0-9]+): /T \1 \2 /
        /^T /!d
        s/sys_enter: NR 29 \([a-f0-9]+, [a-f0-9]*([a-f0-9]{8}),.*/in 29 \1/p
        s/sys_enter: NR (73|115) .*/in \1/p
        s/sys_exit: NR (29|73|115) .*/out \1/p
        s/dma_fence_wait_(start|end):.*/fence \1/p
    ' "$trdir/trace"
    echo ENDTRACE
}
