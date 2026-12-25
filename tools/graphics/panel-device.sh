# Include after setting p, d and dir. No direct panel writes.
tracepath=''
panel_close() {
    if test -n "$tracepath"; then
        echo 0 > "$tracepath/tracing_on"
        echo 0 > "$tracepath/events/enable"
        rmdir "$tracepath" && echo TRACE_CLOSED
    fi
}
panel_open() {
    path=/sys/kernel/tracing/instances/panther-dsi-$$
    mkdir "$path"
    tracepath=$path
    echo 0 > "$tracepath/tracing_on"
    echo local > "$tracepath/trace_clock"
    echo 1 > "$tracepath/events/dpu/dsi_tx/enable"
    echo dpu:dsi_cmd_fifo_status >> "$tracepath/set_event"
    teirq=$(sed -nE 's/^ *([0-9]+):.*gpp0 +3 Edge +exynos-crtc-0$/\1/p' /proc/interrupts)
    test -n "$teirq"
    dsirq=$(sed -nE 's/^ *([0-9]+):.* 1c2c0000\.drmdsim$/\1/p' /proc/interrupts)
    test -n "$dsirq"
    echo "irq == $teirq || irq == $dsirq" > "$tracepath/events/irq/irq_handler_entry/filter"
    echo 1 > "$tracepath/events/irq/irq_handler_entry/enable"
    echo ERRORS $(cat "$p/error_count_te" "$p/error_count_unknown")
}
panel_mode() {
    echo SWITCH "$1"
    echo > "$tracepath/trace"
    echo 1 > "$tracepath/tracing_on"
    "$dir/mode" "$1"
    sleep 0.50
    echo 0 > "$tracepath/tracing_on"
    sed -nE '/^# entries-in-buffer/p
        s/^.* ([0-9]+\.[0-9]+): dsi_cmd_fifo_status: header=([0-9]+) payload=([0-9]+).*/FIFO \1 \2 \3/p
        s/^.* ([0-9]+\.[0-9]+): irq_handler_entry: irq=([0-9]+) name=1c2c0000\.drmdsim.*/DSIRQ \1 \2/p
        s/^.* ([0-9]+\.[0-9]+): irq_handler_entry: irq=([0-9]+) name=exynos-crtc-0.*/TE \1 \2/p
        s/^.* ([0-9]+\.[0-9]+): dsi_tx: type=0x[0-9a-f]+ length=[23] last=([01]) delay=0 tx=\[(60 00|60 08|f7 0f|f0 5a 5a|f0 a5 a5)\].*/TX \1 \2 \3/p' "$tracepath/trace"
    sed -nE 's/^< ([0-9]+\.[0-9]+)> +DSIM_COMMAND.*DATA\[0\]: 0x(60|f7|f0) len: [23].*/DSIM \1 \2/p' "$d/event"|tail -4
    echo ERRORS $(cat "$p/error_count_te" "$p/error_count_unknown")
    echo SWITCH_END "$1"
}
