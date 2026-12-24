#!/bin/bash
# Use only with the already-installed DevProbe test bundle on a Pixel 7.
set -euo pipefail
target=${1:?HDC target}
dir=${2:?CompileArkTS esmodule/debug directory}
dir=$(cd "$dir" && pwd)
test -f "$dir/sourceMaps.json"
cd "$(dirname "$0")"
device() { hdc -t "$target" "$@"; }
[[ $(device shell 'param get ohos.boot.hardware') =~ ^panther[[:space:]]*$ ]]
if device fport ls | grep -Eq 'tcp:1928[01]([[:space:]]|$)'; then
    echo 'DevProbe ports already in use' >&2
    exit 1
fi
device shell 'aa force-stop org.panther.devprobe; power-shell wakeup; sleep 1; aa start -a EntryAbility -b org.panther.devprobe -D; sleep 1'
pid=$(device shell pidof org.panther.devprobe | tr -d '[:space:]')
[[ $pid =~ ^[0-9]+$ ]]
echo "DevProbe PID $pid"
control="ark:$pid@org.panther.devprobe"
debug="ark:$pid@Debugger"
cleanup() {
    if [[ ${added_debug:-} ]]; then device fport rm tcp:19281 "$debug" || true; fi
    if [[ ${added_control:-} ]]; then device fport rm tcp:19280 "$control" || true; fi
}
trap cleanup EXIT
device fport tcp:19280 "$control" |grep 'Forwardport result:OK'
added_control=1
device fport tcp:19281 "$debug" |grep 'Forwardport result:OK'
added_debug=1
node breakpoint.mjs "$target" "$pid" "$dir"
