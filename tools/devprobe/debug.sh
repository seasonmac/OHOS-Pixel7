#!/bin/bash
# Use only with the already-installed DevProbe test bundle on a Pixel 7.
set -euo pipefail
target=${1:?HDC target}
dir=${2:?CompileArkTS esmodule/debug directory}
dir=$(cd "$dir" && pwd)
test -f "$dir/sourceMaps.json"
if [[ ${ARK_CHECK_DISPATCH:-0} == 1 && -n ${CPU_PROFILE:-} ]]; then exit 2; fi
if [[ ${ARK_INTERRUPT_PROFILE:-0} == 1 ]]; then
    [[ -n ${CPU_PROFILE:-} && ${ARK_PAUSED_PROFILE:-0} == 0 ]] || exit 2
    export ARK_PAUSED_PROFILE=1
fi
args=
cpu_tmp=
if [[ -n ${CPU_PROFILE:-} ]]; then
    parent=$(cd "$(dirname "$CPU_PROFILE")" && pwd)
    export CPU_PROFILE="$parent/$(basename "$CPU_PROFILE")"
    test ! -e "$CPU_PROFILE"
    args='--ps probe cpu'
    if [[ ${ARK_PAUSED_PROFILE:-0} == 1 ]]; then args='--ps probe pausedCpu'; fi
fi
cd "$(dirname "$0")"
device() { hdc -t "$target" "$@"; }
[[ $(device shell 'param get ohos.boot.hardware') =~ ^panther[[:space:]]*$ ]]
if device fport ls | grep -Eq 'tcp:1928[01]([[:space:]]|$)'; then
    echo 'DevProbe ports already in use' >&2
    exit 1
fi
device shell 'aa force-stop org.panther.devprobe; power-shell wakeup; sleep 1; aa start -a EntryAbility -b org.panther.devprobe -D '"$args"'; sleep 1'
pid=$(device shell pidof org.panther.devprobe | tr -d '[:space:]')
[[ $pid =~ ^[0-9]+$ ]]
echo "DevProbe PID $pid"
control="ark:$pid@org.panther.devprobe"
debug="ark:$pid@Debugger"
cleanup() {
    local rc=$?
    if [[ $rc != 0 && ${ARK_INTERRUPT_PROFILE:-0} == 1 ]]; then
        # A failed ownership check may leave this test instance suspended.
        device shell "if test \"\$(pidof org.panther.devprobe)\" = $pid; then aa force-stop org.panther.devprobe; fi" || true
    fi
    if [[ -n ${cpu_tmp:-} ]]; then
        unlink "$cpu_tmp/devprobe.json" 2>/dev/null || true
        rmdir "$cpu_tmp" || true
    fi
    if [[ ${added_debug:-} ]]; then device fport rm tcp:19281 "$debug" || true; fi
    if [[ ${added_control:-} ]]; then device fport rm tcp:19280 "$control" || true; fi
}
trap cleanup EXIT
device fport tcp:19280 "$control" |grep 'Forwardport result:OK'
added_control=1
device fport tcp:19281 "$debug" |grep 'Forwardport result:OK'
added_debug=1
if [[ -n ${CPU_PROFILE:-} ]]; then
    umask 077
    cpu_tmp=$(mktemp -d "$parent/.devprobe.XXXXXXXX")
fi
node breakpoint.mjs "$target" "$pid" "$dir" "$cpu_tmp"
if [[ -n ${CPU_PROFILE:-} ]]; then
    if [[ ${ARK_PAUSED_PROFILE:-0} != 1 ]]; then
        device file recv /data/app/el2/100/base/org.panther.devprobe/files/devprobe.json "$cpu_tmp/devprobe.json"
    fi
    chmod 600 "$cpu_tmp/devprobe.json"
    python3 cpu_profile.py "$cpu_tmp/devprobe.json" "$pid"
    python3 -c 'import os, sys; os.link(sys.argv[1], sys.argv[2])' "$cpu_tmp/devprobe.json" "$CPU_PROFILE"
fi
