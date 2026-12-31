# Sourced inside a short-lived sampling subshell, after launch or resume.
rs=$(pidof render_service)
sender=$(for f in /proc/$rs/task/*/comm; do
    read name < "$f"
    if test "$name" = CompThread_0; then
        task=${f%/*}
        echo "${task##*/}"
    fi
done)
priority_is() {
    local path=/proc/$rs/task/$sender
    test -n "$sender" && test "$(pidof render_service)" = "$rs" &&
        grep -qx CompThread_0 "$path/comm" &&
        grep -Eq '^policy +: +0$' "$path/sched" &&
        grep -Eq "^prio +: +$1$" "$path/sched"
}
restore_sender() {
    if test "$target_prio" = 110 && priority_is 110; then
        renice -n 10 -p "$sender" || exit 1
    fi
    priority_is 120 || exit 1
    echo PRIORITY_RESTORED "$rs" "$sender" 120
}
priority_is 120 || exit 1
trap restore_sender EXIT
trap 'exit 1' HUP INT TERM
case "$target_prio" in
    110) renice -n -10 -p "$sender" || exit 1 ;;
    120) ;;
    *) exit 1 ;;
esac
priority_is "$target_prio" || exit 1
echo PRIORITY "$rs" "$sender" "$target_prio"
