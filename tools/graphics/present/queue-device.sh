# Run from capture.sh only on a previously idle tracing system.
(
    set -eu
    root=/sys/kernel/tracing
    rs=$(pidof render_service)
    test -n "$rs"
    test "$(cat "$root/tracing_on")" = 0
    test "$(cat "$root/events/enable")" = 0
    test "$(cat "$root/current_tracer")" = nop
    grep -q '^# entries-in-buffer/entries-written: 0/0 ' "$root/trace"
    grep -q '\[local\]' "$root/trace_clock"
    test "$(param get debug.hitrace.tags.enableflags)" -eq 0
    inst=
    restore_clock() {
        if test -n "$inst"; then
            echo 0 > "$inst/tracing_on"
            echo 0 > "$inst/events/enable"
            rmdir "$inst"
            inst=
        fi
        if test "$(cat "$root/tracing_on")" = 0 && grep -q '\[mono\]' "$root/trace_clock"; then
            echo local > "$root/trace_clock"
        fi
    }
    trap restore_clock EXIT
    if test "${render_sched:-0}" = 1; then
        tid=$(for task in /proc/$rs/task/*; do
            read name < "$task/comm" || continue
            if test "$name" = RSUniRenderThre; then echo "${task##*/}"; fi
        done)
        test -d "/proc/$rs/task/$tid"
        mkdir "$root/instances/panther-rs-$$"
        inst="$root/instances/panther-rs-$$"
        echo 0 > "$inst/tracing_on"
        echo mono > "$inst/trace_clock"
        grep -q '\[mono\]' "$inst/trace_clock"
        echo 2048 > "$inst/buffer_size_kb"
        echo "prev_pid == $tid || next_pid == $tid" > "$inst/events/sched/sched_switch/filter"
        echo "pid == $tid" > "$inst/events/sched/sched_wakeup/filter"
        for e in sched_switch sched_wakeup; do
            echo 1 > "$inst/events/sched/$e/enable"
        done
        echo 1 > "$inst/tracing_on"
        echo RSCHED "$rs" "$tid"
        if test -x "$qdir/sampler"; then
            "$qdir/sampler" "$rs" "$tid" > "$qdir/profile" &
            sampler=$!
        fi
    fi
    hitrace --trace_clock mono -b 16384 -t 9 graphic sync 2>&1 | "$qdir/filter" "$rs"
    if test -n "$inst"; then
        echo 0 > "$inst/tracing_on"
        if test -n "${sampler:-}"; then
            wait "$sampler" || { echo "sampler failed $?"; exit 1; }
            cat "$qdir/profile"
        fi
        test "$(cat /proc/$rs/task/$tid/comm)" = RSUniRenderThre
        grep -q '\[mono\]' "$inst/trace_clock"
        sed -nE '
            s/^# entries-in-buffer\/entries-written: ([0-9]+)\/([0-9]+) .*/RCOUNT \1 \2/p
            s/^.* +([0-9]+)\.([0-9]{6}): sched_switch: .* prev_pid=([0-9]+) .* prev_state=([^ ]+) ==> .* next_pid=([0-9]+) .*/RSW \1\2 \3 \4 \5/p
            s/^.* +([0-9]+)\.([0-9]{6}): sched_wakeup: .* pid=([0-9]+) .*/RWK \1\2 \3/p
        ' "$inst/trace"
    fi
    test "$(pidof render_service)" = "$rs"
    test "$(cat "$root/tracing_on")" = 0
    test "$(param get debug.hitrace.tags.enableflags)" -eq 0
    grep -q '\[mono\]' "$root/trace_clock"
    restore_clock
    grep -q '\[local\]' "$root/trace_clock"
    test "$(cat "$root/events/enable")" = 0
    echo QCLOSED "$rs"
)
