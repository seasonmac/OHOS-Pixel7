# Run via HDC shell after installing the HAPTIC_PRESETS variant of DevProbe.
set -eu
pkg=org.panther.devprobe
param get ohos.boot.hardware |grep -Eq '^panther *$'
test -z "$(pidof "$pkg" || true)"
power-shell dump -a |grep -q 'Current State: SLEEP'
state=/sys/bus/i2c/devices/8-0043/default/vibe_state
test "$(cat "$state")" = 0
cleanup() {
    aa force-stop "$pkg"
    power-shell suspend
}
trap cleanup EXIT
power-shell wakeup
sleep 1
aa start -a EntryAbility -b "$pkg" |grep 'start ability successfully'
last=-1
for i in $(seq 1 480); do
    read v < "$state"
    if test "$v" != "$last"; then
        read t rest < /proc/uptime
        echo state "$t" "$v"
        last=$v
    fi
    sleep 0.005
done
pid=$(pidof "$pkg")
test -n "$pid"
w=$(hidumper -s WindowManagerService -a '-a' |grep -E '^devprobe0 |^Focus window:')
id=$(echo "$w"|sed -nE "s/^devprobe0 +0 +$pid +([0-9]+) .*/\\1/p")
test -n "$id" && echo "$w"|grep -Eq "^Focus window: $id *$" || exit 1
hilog -x -P "$pid" -T DevPreset |grep 'DevPreset:'
trap - EXIT
cleanup
echo DONE
