# Run only as a sampling subshell on an eight-core panther with stock masks.
host=$(pidof composer_host)
test -n "$host" && test "$(cat /sys/devices/system/cpu/online)" = 0-7 || exit 1
case "$target_mask" in ff|3f) ;; *) exit 1 ;; esac
ipc_threads() {
    for task in /proc/$host/task/*; do
        if grep -q '^OS_IPC_' "$task/comm"; then echo "${task##*/}"; fi
    done
}
mask_is() {
    grep -q '^OS_IPC_' "/proc/$host/task/$1/comm" &&
        taskset -p "$1" |grep -q "mask: $2$"
}
threads=$(ipc_threads)
test -n "$threads"
for tid in $threads; do mask_is "$tid" ff || exit 1; done
changed=''
restore_masks() {
    failed=0
    for tid in $changed; do
        if mask_is "$tid" 3f; then
            taskset -p ff "$tid" >/dev/null || failed=1
        fi
    done
    for tid in $threads; do mask_is "$tid" ff || failed=1; done
    test "$failed" = 0 || exit 1
    echo MASK_RESTORED "$host" ff $threads
}
trap restore_masks EXIT
trap 'exit 1' HUP INT TERM
if test "$target_mask" = 3f; then
    for tid in $threads; do
        changed="$changed $tid"
        taskset -p 3f "$tid" >/dev/null || exit 1
        mask_is "$tid" 3f || exit 1
    done
fi
check_masks() {
    test "$(pidof composer_host)" = "$host" && test "$(ipc_threads)" = "$threads" || return 1
    for tid in $threads; do mask_is "$tid" "$target_mask" || return 1; done
}
echo MASK "$host" "$target_mask" $threads
