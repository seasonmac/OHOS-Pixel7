set -eu
ulimit -c 0
cd /sys/kernel/tracing/instances
mkdir natural267_$$
trap 'cd /sys/kernel/tracing/instances; echo 0 >natural267_$$/tracing_on; rmdir natural267_$$' EXIT
cd natural267_$$
echo 0 >tracing_on
echo mono >trace_clock
echo 'name == "gpu_util"' >events/power/clock_set_rate/filter
echo 1 >events/power/clock_set_rate/enable
echo 1 >events/power/gpu_frequency/enable
gpu=/sys/class/misc/mali0/device
snapshot() {
    cat "$gpu/governor" "$gpu/clock_info" "$gpu/time_in_state"
    echo TEMP $(cat /sys/class/thermal/thermal_zone[234]/temp /sys/class/power_supply/maxfg/temp)
}
snapshot
test "$(cat "$gpu/hint_min_freq")" = 202000
test "$(cat "$gpu/governor")" = quickstep
echo 1 >tracing_on
rc=0
timeout 6 env LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$1" 2>&1 || rc=$?
sleep .2
echo 0 >tracing_on
echo RC=$rc
snapshot
echo TRACE
cat trace
echo FINISHED
