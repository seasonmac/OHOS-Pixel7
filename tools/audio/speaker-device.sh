# Sent via USB after the two probe binaries have been verified.
set -eu
cd "$dir"
chmod 700 routes render
base=/sys/kernel/debug/asoc/google,aoc-snd-card
host=$(pidof audio_host)
server=$(pidof audio_server)
identity() {
    test "$(pidof audio_host)" = "$host"
    test "$(pidof audio_server)" = "$server"
    echo AUDIO "$host" "$server"
    cat /proc/sys/kernel/random/boot_id
}
sample() {
    echo PHASE "$1"
    cut -d' ' -f1 /proc/uptime
    ./routes > controls.log
    grep -E ' (R )?(Digital PCM Volume|AMP PCM Gain|DSP Booted|DSP1 Firmware|AMP Enable|PCM Source|BUILDIN MIC POWER STATE|EP1 TX Mixer INTERNAL_MIC_TX|TDM_0_RX Mixer EP6|DSP RX2 Source|DSP1 Protection cd [A-Z_0-9]+) = ' controls.log
    for widget in 'aoc_path/dapm/EP6 Playback' aoc_path/dapm/TDM_0_RX aoc_path/dapm/INTERNAL_MIC_TX \
        'spi7.0/dapm/Main AMP' 'spi7.1/dapm/R Main AMP' spi7.0/dapm/SPK 'spi7.1/dapm/R SPK'; do
        head -1 "$base/$widget"
    done
}
identity
sha256sum /vendor/lib64/libaudio_render_adapter.z.so
sample idle > idle.log
cat idle.log
for side in '' 'R '; do
    grep -Eq "^[0-9]+ ${side}AMP Enable = 0$" idle.log
    grep -Eq "^[0-9]+ ${side}DSP1 Firmware = Protection$" idle.log
    grep -Eq "^[0-9]+ ${side}Digital PCM Volume = 0$" idle.log
    for key in CSPL_ENABLE CAL_SET_STATUS; do
        grep -Eq "^[0-9]+ ${side}DSP1 Protection cd $key = 1$" idle.log
    done
    for key in CSPL_ERRORNO BDLOG_OVER_TEMP_COUNT BDLOG_OVER_EXC_COUNT BDLOG_ABNORMAL_MUTE; do
        grep -Eq "^[0-9]+ ${side}DSP1 Protection cd $key = 0$" idle.log
    done
done
grep -Eq '^[0-9]+ BUILDIN MIC POWER STATE = 0$' idle.log
grep -Eq '^[0-9]+ EP1 TX Mixer INTERNAL_MIC_TX = 0$' idle.log
./render > stream.log &
child=$!
sleep 1.5
echo PROGRESS $(wc -l < stream.log)
sample early
sleep 2
echo PROGRESS $(wc -l < stream.log)
sample late
rc=0
wait "$child" || rc=$?
cat stream.log
sleep 6
sample stopped
identity
echo RENDER_RC "$rc"
