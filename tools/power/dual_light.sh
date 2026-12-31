#!/bin/bash
# For the disposable optical DevProbe only. Keep the original manual setting.
set -euo pipefail
export LC_ALL=C
target=${1:?panther serial}
level=${2:?179, 30 or 7}
out=${3:?new directory}
case $level in 179|30|7) ;; *) exit 2 ;; esac
mkdir "$out"
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
"$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android35-clang++" \
    -static-libstdc++ -std=c++17 -O2 -fno-rtti -fno-exceptions -Wall -Werror \
    -s scripts/panther-usf/optical.cpp -ldl -o "$out/optical"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/panther_usf/libusf.so' | grep '^ff84beb21ff53233cb7d47e016b138a16d260a173e1b02b80de6e33d8cc52093 '
before=$(phone 'hidumper -s DisplayPowerManagerService')
grep -q 'Auto Adjust Brightness: OFF' <<<"$before"
grep -q 'Display Id=0 State=0 .* Brightness=179$' <<<"$before"
if grep -q OverrideBrightness <<<"$before"; then exit 1; fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/optical.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/optical\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; unlink $dir/raw; rmdir $dir"' EXIT
hdc -t "$target" file send "$out/optical" "$dir/probe" >/dev/null
phone "sha256sum $dir/probe"|grep -F "$(shasum -a 256 "$out/optical"|cut -d' ' -f1)"
phone "set -e
chmod 700 $dir/probe
cat /proc/sys/kernel/random/boot_id
aa force-stop org.panther.devprobe
cleanup() {
    set +e
    power-shell display -r
    aa force-stop org.panther.devprobe
    # Suspending during the restore animation can persist an intermediate value.
    sleep 2
    hidumper -s DisplayPowerManagerService
    power-shell suspend
    sleep 1
    hidumper -s DisplayPowerManagerService
    echo panel=\$(cat /sys/class/backlight/panel0-backlight/actual_brightness)
}
trap cleanup EXIT
power-shell wakeup
sleep 1
power-shell display -o $level
sleep 1
aa start -b org.panther.devprobe -a EntryAbility --ps probe optical
LD_LIBRARY_PATH=/vendor/panther_usf /vendor/bin/panther_usf/linker64 $dir/probe --light >$dir/raw & job=\$!
sleep 1
p=\$(pidof org.panther.devprobe)
test -n \"\$p\"
echo pid=\$p
for i in 1 2 3 4; do
    cat /sys/class/backlight/panel0-backlight/actual_brightness
    sleep 4
done
wait \$job
cat $dir/raw
hilog -x -P \"\$p\" -T DevProbe |grep -E 'opt |load status'
hidumper -s SensorService -a '-o' |grep -o 'sensorType:[A-Z ]*'" >"$out/run.log"
python3 tools/power/check_feedback.py "$out/run.log"
grep -q 'SuspendDevice' "$out/run.log"
test "$(grep -cx 'DeviceBrightness=179' "$out/run.log")" = 2
test "$(grep -cx 'Auto Adjust Brightness: OFF' "$out/run.log")" = 2
grep -q 'Display Id=0 State=0 .* Brightness=179$' "$out/run.log"
grep -qx 'panel=2521' "$out/run.log"
