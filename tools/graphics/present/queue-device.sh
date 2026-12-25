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
    restore_clock() {
        if test "$(cat "$root/tracing_on")" = 0 && grep -q '\[mono\]' "$root/trace_clock"; then
            echo local > "$root/trace_clock"
        fi
    }
    trap restore_clock EXIT
    hitrace --trace_clock mono -b 16384 -t 9 graphic sync 2>&1 | "$qdir/filter" "$rs"
    test "$(pidof render_service)" = "$rs"
    test "$(cat "$root/tracing_on")" = 0
    test "$(param get debug.hitrace.tags.enableflags)" -eq 0
    grep -q '\[mono\]' "$root/trace_clock"
    restore_clock
    grep -q '\[local\]' "$root/trace_clock"
    test "$(cat "$root/events/enable")" = 0
    echo QCLOSED "$rs"
)
