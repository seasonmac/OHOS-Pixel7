# Run from the probe work directory, with the test HAP installed and
# camera permission already granted. Never interact with permission dialogs.
kit_app() {
    test -z "$(pidof org.panther.devprobe || true)" || return 1
    power-shell wakeup || return 1
    if test "${kit_stream:-0}" = 1; then
        aa start -b org.panther.devprobe -a EntryAbility --ps probe kitStream || return 1
    elif test "${kit_live:-0}" = 1; then
        aa start -b org.panther.devprobe -a EntryAbility --ps probe kitLive || return 1
    elif test "${kit_display:-0}" = 1; then
        aa start -b org.panther.devprobe -a EntryAbility --ps probe kitDisplay || return 1
    else
        aa start -a EntryAbility -b org.panther.devprobe -W || return 1
    fi
    sleep 1
    kit_pid=$(pidof org.panther.devprobe) || return 1
    case "$kit_pid" in ''|*[!0-9]*) return 1 ;; esac
    echo "kit_app_pid=$kit_pid"
    layout=$(mktemp -d /data/local/tmp/kitui.XXXXXXXX) || return 1
    allowed=0
    if uitest dumpLayout -p "$layout/ui.json" &&
        grep -qF '"text":"Test preview"' "$layout/ui.json" &&
        grep -qF '"bounds":"[353,1249][728,1369]"' "$layout/ui.json"; then
        allowed=1
    fi
    rm -f "$layout/ui.json"
    rmdir "$layout"
    test "$allowed" = 1 || return 1
    windows=$(hidumper -s WindowManagerService -a '-a') || return 1
    focus=$(echo "$windows" | sed -n 's/^Focus window: *//p')
    case "$focus" in ''|*[!0-9]*) return 1 ;; esac
    echo "$windows" | grep -Eq "^devprobe0 +0 +$kit_pid +$focus +" || return 1
    uitest uiInput click 540 1309 || return 1
}
kit_result() {
    test -n "${kit_pid:-}" || return 1
    sleep 1
    test "$(pidof org.panther.devprobe)" = "$kit_pid" || return 1
    hilog -x -P "$kit_pid" -T KitProbe | grep 'KitProbe:'
}
