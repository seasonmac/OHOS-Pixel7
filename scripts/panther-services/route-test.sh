set -u
cd /data/local/tmp/fix1954-DtQL
base=/sys/kernel/debug/asoc/google,aoc-snd-card
read_path(){
 date
 for f in "$base/aoc_path/dapm/EP6 Playback" "$base/aoc_path/dapm/EP6_RX" "$base/aoc_path/dapm/TDM_0_RX Mixer" "$base/aoc_path/dapm/TDM_0_RX" "$base/spi7.0/dapm/SPK" "$base/spi7.1/dapm/R SPK"; do
 head -1 "$f"
 done
}
read_path
./tone &
p=$!
sleep .65
read_path
ls -l /proc/$(pidof audio_host)/fd|grep /dev/snd
hidumper -s 3009 |grep -iE 'Highest priority|device name:SPEAKER|Input Devices|stream id|audioRenderer' |head -14
sleep .7
read_path
wait $p
echo result=$?
sleep 6
read_path
dmesg|grep -iE 'main amp event|cs35l41.*(failed|fault)|aoc.*underrun'|tail -9
hilog -x -T AudioRunningLock|tail -14
