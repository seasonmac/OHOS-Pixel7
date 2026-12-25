# Only trace composer_host and events targeting it in an isolated instance.
hostfilter() {
    local sep=''
    for t in /proc/$host/task/*; do
        printf '%s%s == %s' "$sep" "$1" "${t##*/}"
        sep=' || '
    done
    echo
}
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
    threads=$(hostfilter common_pid)
    test -n "$threads"
    for e in sys_enter sys_exit; do
        echo "($threads) && (id == 29 || id == 73 || id == 115)" > "$trdir/events/raw_syscalls/$e/filter"
        echo 1 > "$trdir/events/raw_syscalls/$e/enable"
    done
    for e in dma_fence_wait_start dma_fence_wait_end; do
        echo "$threads" > "$trdir/events/dma_fence/$e/filter"
        echo 1 > "$trdir/events/dma_fence/$e/enable"
    done
    if test "$trace" = 2; then
        echo "to_proc == $host && reply == 0" > "$trdir/events/binder/binder_transaction/filter"
        echo "$threads" > "$trdir/events/binder/binder_transaction_received/filter"
        echo "$(hostfilter pid)" > "$trdir/events/sched/sched_wakeup/filter"
        echo "$(hostfilter next_pid)" > "$trdir/events/sched/sched_switch/filter"
        for e in binder/binder_transaction binder/binder_transaction_received sched/sched_wakeup sched/sched_switch; do
            echo 1 > "$trdir/events/$e/enable"
        done
    fi
}
traceclose() {
    if test -n "${trdir:-}"; then
        echo 0 > "$trdir/tracing_on"
        echo 0 > "$trdir/events/enable"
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
    if test "$trace" = 2; then echo IPC_V1; fi
    # Retain TID, local timestamp, event ID and ioctl request only.
    # No pointers, fence payloads or application data in the exported trace.
    sed -nE '
        /^# entries-in-buffer/p
        s/^.* +([0-9]+\.[0-9]+): sched_wakeup: .* pid=([0-9]+) .*/I \2 \1 wake/p
        s/^.* +([0-9]+\.[0-9]+): sched_switch: .* next_pid=([0-9]+) .*/I \2 \1 run/p
        s/^.* +\([ ]*([0-9]+)\) +\[[0-9]+\] +[^ ]+ +([0-9]+\.[0-9]+): binder_transaction: transaction=([0-9]+) .*/I \1 \2 send \3/p
        s/^.*-([0-9]+) +.* +([0-9]+\.[0-9]+): binder_transaction_received: transaction=([0-9]+).*/I \1 \2 recv \3/p
        s/^.*-([0-9]+) +\( *[0-9]+\) +\[[0-9]+\] +[^ ]+ +([0-9]+\.[0-9]+): /T \1 \2 /
        /^T /!d
        s/sys_enter: NR 29 \([a-f0-9]+, [a-f0-9]*([a-f0-9]{8}),.*/in 29 \1/p
        s/sys_enter: NR (73|115) .*/in \1/p
        s/sys_exit: NR (29|73|115) .*/out \1/p
        s/dma_fence_wait_(start|end):.*/fence \1/p
    ' "$trdir/trace"
    echo ENDTRACE
}
