#!/system/bin/sh
# Run through hdc shell after installing the CAMERA_LIST variant.
set -eu
cat /proc/sys/kernel/random/boot_id
cleanup() {
    aa force-stop org.panther.devprobe
    power-shell suspend
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
power-shell wakeup
for n in 1 2 3; do
 aa force-stop org.panther.devprobe
 sleep 1
 aa start -a EntryAbility -b org.panther.devprobe -W
 sleep 1
 p=$(pidof org.panther.devprobe)
 test -n "$p"
 echo pid="$p"
 hilog -x -P "$p" -T DevProbe|grep -E 'Camera |load status='
 hidumper -s WindowManagerService -a '-a' |grep -E '^Focus window:|^devprobe0 '
done
pidof camera_service
