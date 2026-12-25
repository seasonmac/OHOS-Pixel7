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
"$1" "$2" "$3" &
probe=$!
sleep 4
hitrace --trace_clock mono -b 8192 -t 4 zaudio 2>&1 |
    grep -E '^# entries-in-buffer|HpaeSinkInputNode::DoProcess underflow|HpaeRendererStreamImpl::(Drain|Stop)|RendererInServer::(Drain|Stop)|::DrainAudioStream|::StopAudioStream|HpaeRendererStreamImpl::underrun'
wait "$probe"
restore_clock
idle
echo TRACE_DONE
