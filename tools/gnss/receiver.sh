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

# Match the exact executable mapping of this session. Never signal a process
# based only on a name, a reused PID or a similarly named file.
receiver_owns() {
    case "$1" in gpsd|lhd) ;; *) return 1 ;; esac
    case "$2" in ''|*[!0-9]*|0|1) return 1 ;; esac
    test -r "/proc/$2/maps" || return 1
    while IFS= read -r mapping; do
        case "$mapping" in *" $PWD/$1") return 0 ;; esac
    done <"/proc/$2/maps"
    return 1
}

receiver_shutdown() {
    for daemon in gpsd lhd; do
        child=$(cat "$daemon.pid" 2>/dev/null) || continue
        receiver_owns "$daemon" "$child" || continue
        echo "after_cleanup=$daemon"
        kill -TERM "$child" 2>/dev/null || true
        sleep 1
        if receiver_owns "$daemon" "$child"; then
            kill -KILL "$child" 2>/dev/null || true
        fi
    done
    # The launch wrappers include timeout and log filtering. Wait for both
    # before the outer control script checks refcnt and releases the wake lock.
    if test -n "${gp:-}"; then wait "$gp" || true; gp=; fi
    if test -n "${lp:-}"; then wait "$lp" || true; lp=; fi
}
