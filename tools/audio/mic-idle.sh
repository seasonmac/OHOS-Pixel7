#!/bin/bash
# Run with the freshly signed, disposable microphone HAP. Never request permission.
set -euo pipefail
target=${1:?serial}
hap=${2:?signed microphone HAP}
phone() { hdc -t "$target" shell "$1"; }
WITH_MIC=1 python3 tools/devprobe/check.py "$hap"
phone 'param get ohos.boot.hardware' |grep -Eq '^panther *$'
phone 'power-shell dump -a' |grep 'Current State: SLEEP'
installed=$(phone 'bm dump -a')
grep -q ohos <<<"$installed"
if grep -q org.panther.devprobe <<<"$installed"; then exit 2; fi
host=$(phone 'pidof audio_host'|tr -d '\r')
[[ "$host" =~ ^[0-9]+$ ]]
idle() {
    local route
    route=$(sh tools/audio/routes.sh "$target")
    grep -Ex '[0-9]+ BUILDIN MIC POWER STATE = 0' <<<"$route"
    grep -Ex '[0-9]+ EP1 TX Mixer INTERNAL_MIC_TX = 0' <<<"$route"
    grep -qx COMPLETE <<<"$route"
    phone "test \"\$(pidof audio_host)\" = $host && ls -l /proc/$host/fd" |
        python3 -c 'import sys; s=sys.stdin.read(); sys.exit(not ("/dev/snd/controlC0" in s and "/dev/snd/pcmC0D8c" not in s))'
    echo "audio_host=$host idle"
}
phone 'cat /proc/sys/kernel/random/boot_id'
idle
hdc -t "$target" install "$hap" |grep 'install bundle successfully'
cleanup() {
    phone 'bm uninstall -n org.panther.devprobe; power-shell suspend'
}
trap cleanup EXIT
phone 'power-shell wakeup'
for round in 1 2; do
    phone 'aa start -b org.panther.devprobe -a EntryAbility' |grep 'start ability successfully'
    sleep 2
    pid=$(phone 'pidof org.panther.devprobe'|tr -d '\r')
    [[ $pid =~ ^[0-9]+$ && $pid != "${old:-}" ]]
    echo "round=$round pid=$pid"
    old=$pid
    idle
    log=$(phone "hilog -x -P $pid -T DevProbe" |grep 'DevProbe: MIC ')
    echo "$log"
    grep -q 'MIC permission=-1' <<<"$log"
    if grep -v 'MIC permission=-1' <<<"$log"; then exit 1; fi
    phone 'aa force-stop org.panther.devprobe' |grep 'success'
done
idle
echo IDLE_OK
