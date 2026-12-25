# Trace the composer and, at level 3, the RenderService display submitter.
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
    echo 1024 > "$trdir/buffer_size_kb"
    threads=$(hostfilter common_pid)
    test -n "$threads"
    sysfilter="($threads) && (id == 29 || id == 73 || id == 115)"
    wakes=$(hostfilter pid)
    runs=$(hostfilter next_pid)
    if test "$trace" = 3; then
        sender=$(for f in /proc/$rs/task/*/comm; do
            read name < "$f"
            if test "$name" = CompThread_0; then
                task=${f%/*}
                echo "${task##*/}"
            fi
        done)
        test -n "$sender" && test -d "/proc/$rs/task/$sender" || exit 1
        sysfilter="($sysfilter) || (common_pid == $sender && (id == 29 || id == 73 || id == 98 || id == 22 || id == 115))"
        wakes="$wakes || pid == $sender"
        runs="$runs || next_pid == $sender"
    fi
    for e in sys_enter sys_exit; do
        echo "$sysfilter" > "$trdir/events/raw_syscalls/$e/filter"
        echo 1 > "$trdir/events/raw_syscalls/$e/enable"
    done
    for e in dma_fence_wait_start dma_fence_wait_end; do
        echo "$threads" > "$trdir/events/dma_fence/$e/filter"
        echo 1 > "$trdir/events/dma_fence/$e/enable"
    done
    if test "$trace" -ge 2; then
        tx="to_proc == $host && reply == 0"
        if test "$trace" = 3; then
            tx="($tx) || (($threads) && to_proc == $rs && to_thread == $sender && reply == 1)"
        fi
        echo "$tx" > "$trdir/events/binder/binder_transaction/filter"
        echo "$threads" > "$trdir/events/binder/binder_transaction_received/filter"
        echo "$wakes" > "$trdir/events/sched/sched_wakeup/filter"
        echo "$runs" > "$trdir/events/sched/sched_switch/filter"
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
    if test "$trace" -ge 2; then echo IPC_V1; fi
    if test "$trace" = 3; then echo SUBMITTER "$rs" "$sender"; echo REPLIES_V1; fi
    # Retain TID, local timestamp, event ID and ioctl request only.
    # No pointers, fence payloads or application data in the exported trace.
    if test "${PACE_SUBMIT:-0}" = 1; then
        sed -nE '
            s/^.* +([0-9]+\.[0-9]+): sched_wakeup: .* pid=([0-9]+) prio=([0-9]+) target_cpu=([0-9]+).*/CPU \2 \1 wake \3 \4/p
            s/^.*\[([0-9]+)\] +[^ ]+ +([0-9]+\.[0-9]+): sched_switch: .* prev_prio=(-?[0-9]+) .* next_pid=([0-9]+) next_prio=([0-9]+).*/CPU \4 \2 run \5 \1 \3/p
        ' "$trdir/trace"
    fi
    sed -nE '
        /^# entries-in-buffer/p
        s/^.* +([0-9]+\.[0-9]+): sched_wakeup: .* pid=([0-9]+) .*/I \2 \1 wake/p
        s/^.* +([0-9]+\.[0-9]+): sched_switch: .* next_pid=([0-9]+) .*/I \2 \1 run/p
        s/^.*-([0-9]+) +.* +([0-9]+\.[0-9]+): binder_transaction: transaction=[0-9]+ .* reply=1 .*/I \1 \2 reply/p
        s/^.*-([0-9]+) +\([ ]*([0-9]+)\) +\[[0-9]+\] +[^ ]+ +([0-9]+\.[0-9]+): binder_transaction: transaction=([0-9]+) .*/I \2 \3 send \4 \1/p
        s/^.*-([0-9]+) +.* +([0-9]+\.[0-9]+): binder_transaction_received: transaction=([0-9]+).*/I \1 \2 recv \3/p
        s/^.*-([0-9]+) +\( *[0-9]+\) +\[[0-9]+\] +[^ ]+ +([0-9]+\.[0-9]+): /T \1 \2 /
        /^T /!d
        s/sys_enter: NR 29 \([a-f0-9]+, [a-f0-9]*([a-f0-9]{8}),.*/in 29 \1/p
        s/sys_enter: NR (22|73|98|115) .*/in \1/p
        s/sys_exit: NR (22|29|73|98|115) .*/out \1/p
        s/dma_fence_wait_(start|end):.*/fence \1/p
    ' "$trdir/trace"
    echo ENDTRACE
}
