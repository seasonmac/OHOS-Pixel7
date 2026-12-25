#!/bin/bash
# Only a freshly built WITH_SPEAKER=1 DevProbe signed for this test.
set -euo pipefail
serial=${1:?USB target}
hap=${2:?silent speaker HAP}
d=${3:?new result directory}
mkdir "$d"
WITH_SPEAKER=1 python3 tools/devprobe/check.py "$hap"
LC_ALL=C shasum -a256 "$hap" >"$d/hap.sha256"
hdc list targets -v | awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected" {ok=1} END {exit !ok}'
phone(){ hdc -t "$serial" shell "$1"; }
phone 'param get ohos.boot.hardware' |grep -Eq '^panther *$'
sh tools/audio/routes.sh "$serial" >"$d/before.log"
for side in '' 'R '; do
    grep -Eq "^[0-9]+ ${side}AMP Enable = 0$" "$d/before.log"
done
phone 'power-shell dump -a'|grep 'Current State: SLEEP'
apps=$(phone 'bm dump -a')
[[ "$apps" == *com.ohos.launcher* && "$apps" != *org.panther.devprobe* ]]
hdc -t "$serial" install "$hap" |tee "$d/install.log"
grep -q 'install bundle successfully' "$d/install.log"
cleanup(){
 phone 'aa force-stop org.panther.devprobe; power-shell suspend'
 hdc -t "$serial" uninstall org.panther.devprobe|tee "$d/remove.log"
}
trap cleanup EXIT
for run in 1-direct 2-pause 3-pause 4-direct 5-pause 6-direct 7-direct 8-pause; do
 mode=speaker
 if [[ $run == *-pause ]]; then mode=speakerPause; fi
 phone 'aa force-stop org.panther.devprobe
 power-shell wakeup
 sleep 1
 cat /proc/sys/kernel/random/boot_id
 pidof audio_host audio_server
 aa start -b org.panther.devprobe -a EntryAbility --ps probe '"$mode"'
 sleep 1
 p=$(pidof org.panther.devprobe) || exit 1
 echo PID "$p"
 base=/sys/kernel/debug/asoc/google,aoc-snd-card
 for i in $(seq 1 14); do
     cut -d" " -f1 /proc/uptime
     head -1 "$base/spi7.0/dapm/SPK"
     head -1 "$base/spi7.1/dapm/R SPK"
     sleep 1
 done
 hilog -x -P "$p" |grep -E "DevSpeaker:|\[(DrainAudioStreamInner|StopAudioStream|PauseAudioStream)\]"
 pidof audio_host audio_server
 pidof org.panther.devprobe' >"$d/$run.log"
 tail -5 "$d/$run.log"
 grep -q 'released media=' "$d/$run.log"
done
