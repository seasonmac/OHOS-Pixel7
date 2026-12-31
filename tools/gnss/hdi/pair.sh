set -eu
test "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)"
test ! /dev/binder -ef /proc/1/root/dev/binderfs/binder
echo binder_isolated=1
export LD_LIBRARY_PATH=$PWD
mode=serve
if test -f candidate.so; then mode=candidate; fi
./gnss-hdi "$mode" >server.log 2>&1 &
server=$!
finish() {
    for pid in "${old:-}" "${active:-}"; do
        test -n "$pid" || continue
        kill -TERM "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    done
    kill -TERM "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    grep -E '^(instance=|service_candidate=|server_pid=|binder_ready=|server_exit=)' server.log || true
}
trap finish EXIT
for i in 1 2 3 4 5; do
    grep -qx binder_ready=1 server.log && break
    sleep 1
done
grep -qx binder_ready=1 server.log
if test "$1" = binder-stale; then
    ./gnss-hdi hold >old.log &
    old=$!
    for i in 1 2 3 4 5; do
        grep -qx old_callback_alive=1 old.log && break
        sleep 1
    done
    grep -x old_callback_alive=1 old.log
    ./gnss-hdi binder-session >active.log &
    active=$!
    for i in $(seq 1 15); do
        grep -qx star_table=1 active.log && break
        sleep 1
    done
    grep -qx star_table=1 active.log
    kill -TERM "$old"
    wait "$old" 2>/dev/null || true
    old=
    before=$(grep -cx star_table=1 active.log)
    rc=0
    wait "$active" || rc=$?
    active=
    after=$(grep -cx star_table=1 active.log)
    echo "post_exit_reports=$((after-before))"
    cat active.log
    test "$rc" = 0
    test "$after" -ge "$((before+2))"
else
    ./gnss-hdi "$1"
fi
if test "$1" = binder-death; then
    for i in $(seq 1 30); do
        kill -0 "$server"
        grep -qx RESTORED broker.log && break
        sleep 1
    done
    grep -qx RESTORED broker.log
    test "$(cat /sys/bus/spi/devices/spi5.0/nstandby)" = 0
    test "$(cat /sys/module/bcm47765/refcnt)" = 0
    echo server_alive_after_recovery=1
    ./gnss-hdi binder-check
fi
kill -0 "$server"
echo binder_pair=verified
