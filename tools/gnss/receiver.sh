# Read counters only. Some panther kernels keep SPI message totals at zero
# even during firmware transfer. The bcm47765 IRQ is named ttyBCM.
receiver_snapshot() (
    irq=-1
    if line=$(grep -E '[[:space:]]ttyBCM$' /proc/interrupts 2>/dev/null); then
        set -- $line
        shift
        for count in "$@"; do
            case "$count" in *[!0-9]*|'') break ;; esac
            if test "$irq" = -1; then irq=0; fi
            irq=$((irq+count))
        done
    fi
    pps=$(cat /sys/devices/platform/bbd_pps/pps_assert 2>/dev/null || true)
    seq=${pps##*#}
    case "$seq" in ''|*[!0-9]*) seq=-1 ;; esac
    echo "receiver=$phase pin=$(cat "$spi/nstandby") refs=$(cat /sys/module/bcm47765/refcnt) irq=$irq pps=$seq messages=$(cat "$spi/statistics/messages") errors=$(cat "$spi/statistics/errors")"
)
