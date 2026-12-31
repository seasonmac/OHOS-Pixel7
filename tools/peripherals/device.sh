#!/system/bin/sh
set -eu
test "$(param get ohos.boot.hardware | sed 's/ *$//')" = panther
power-shell dump -a | grep 'Current State: SLEEP'
cat /proc/sys/kernel/random/boot_id
buses() {
    for d in i2c/8-0008 spi/spi5.0 platform/odm:goodixfp platform/cpif spi/spi9.0; do
        path=/sys/bus/${d%/*}/devices/${d#*/}
        if [ ! -r "$path/modalias" ]; then echo "$d missing"; continue; fi
        driver=unbound
        if [ -L "$path/driver" ]; then driver=$(readlink "$path/driver"); fi
        echo "$d $(cat "$path/modalias") ${driver##*/}"
    done
}
buses
cleanup() {
    aa force-stop org.panther.devprobe
    power-shell suspend
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
power-shell wakeup
for i in 1 2 3; do
    aa force-stop org.panther.devprobe
    sleep 1
    aa start -b org.panther.devprobe -a EntryAbility -W
    sleep 2
    p=$(pidof org.panther.devprobe)
    test -n "$p"
    echo round="$i" pid="$p"
    result=$(hilog -x -P "$p" -T DevPeripheral)
    echo "$result"
    for key in nfcCap locationCap authCap usbCap phoneCap nfcOpen locationEnabled fingerprint usbCount slots simState0 radio0 complete; do
        test "$(echo "$result" | grep -c "DevPeripheral: $key=")" = 1
    done
    echo "$result" | grep -q 'DevPeripheral: complete=true$'
done
buses
