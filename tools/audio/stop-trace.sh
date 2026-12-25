# Run on-device, with the path to the silent probe and the client library.
set -eu
root=/sys/kernel/tracing
idle() {
    test "$(cat "$root/tracing_on")" = 0
    test "$(cat "$root/events/enable")" = 0
    test "$(cat "$root/current_tracer")" = nop
    grep -q '^# entries-in-buffer/entries-written: 0/0 ' "$root/trace"
    grep -q '\[local\]' "$root/trace_clock"
    test "$(param get debug.hitrace.tags.enableflags)" -eq 0
}
idle
restore_clock() {
    if test "$(cat "$root/tracing_on")" = 0 && grep -q '\[mono\]' "$root/trace_clock"; then
        echo local > "$root/trace_clock"
    fi
}
trap restore_clock EXIT
trace_audio() {
    hitrace --trace_clock mono -b 8192 -t "$1" zaudio 2>&1 |
        grep -E '^# entries-in-buffer|HpaeSinkInputNode::DoProcess underflow|HpaeRendererStreamImpl::(Start|Drain|Stop)|::DrainAudioStream|::StopAudioStream|HpaeRendererStreamImpl::underrun|RendererInServer (OnWriteData cacheCount|near underrun)'
}
if test "${4:-}" = full; then
    trace_audio 9 &
    tracing=$!
    sleep 1
    result=0
    "$1" "$2" "$3" || result=$?
    wait "$tracing"
    test "$result" = 0
else
    "$1" "$2" "$3" &
    probe=$!
    sleep 4
    trace_audio 4
    wait "$probe"
fi
restore_clock
idle
echo TRACE_DONE
