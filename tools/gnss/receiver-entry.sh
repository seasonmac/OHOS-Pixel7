#!/bin/sh
# Offline CP2A session entry. No init job, no automatic positioning.
set -eu
umask 077
unset LD_LIBRARY_PATH LD_PRELOAD ENV BASH_ENV
export PATH=/system/bin:/bin
pkg=/vendor/bin/panther_gnss
case "${1-check}" in
    check)
        test "$#" -le 1 || exit 2
        # Resolve only the read-only verifier relative to this script.
        # Nothing from this directory is executed or sourced by check.
        case "$0" in */*) pkg=${0%/*} ;; *) pkg=. ;; esac ;;
    serve)
        test "$#" -eq 1 || exit 2
        test "$0" -ef "$pkg/receiver" || exit 3 ;;
    handle)
        test "$#" -eq 2 || exit 2
        test "$0" -ef "$pkg/receiver" || exit 3
        test -S /proc/self/fd/9 || exit 3
        case "$2" in *[!0-9]*|'') exit 2 ;; esac
        test "$2" -ge 1 && test "$2" -le 60000 || exit 2 ;;
    run)
        test "$#" -eq 2 || exit 2
        case "$2" in [1-9]|[1-5][0-9]|60) ;; *) exit 2 ;; esac
        test "$0" -ef "$pkg/receiver" || exit 3 ;;
    *) exit 2 ;;
esac
unset CDPATH
cd "$pkg"
test "$(id -u)" = 0
# OHOS param prints a trailing space on this build.
board=$(param get ohos.boot.hardware)
test "${board% }" = panther
test "$(uname -r)" = 6.1.162-android14-11-panther-ohos61
sha256sum -cs SHA256SUMS
test -c /dev/ttyBCM
test -c /dev/bbd_control
test -w /sys/power/wake_lock
test -w /sys/power/wake_unlock
test -r /sys/module/bcm47765/refcnt
test -w /sys/bus/spi/devices/spi5.0/nstandby
test -d /data/vendor
if test "${1-check}" = check; then echo receiver_package=verified; exit 0; fi

if test "$1" = serve; then exec "$pkg/broker"; fi
if test "$1" = handle; then "$pkg/broker" verify; fi

# mkdir provides exclusive admission. Never clean a lock left by another process.
work=/data/local/tmp/panther-gnss-session
mkdir -m 700 "$work"
trap 'cd /; rm -rf "$work"' EXIT
cd "$work"
tar xf "$pkg/gps.tar"
if test "$1" = handle; then
    export duration=60 adapter=2 diag=0 rate=$2
else
    export duration=$2 adapter=1 diag=0
fi
# Run in a subshell so session-control can own its own EXIT recovery trap.
# The only retained output is the sanitized event stream on stdout.
sh "$pkg/session-control.sh" >result.log || { cat result.log; exit 1; }
cat result.log
test "$(tail -n 1 result.log)" = RESTORED
grep -qx ISOLATED result.log
grep -qx STOPPED result.log
if test "$1" = handle; then
    grep -qx 'client_exit=0' result.log
else
    grep -Eq '^client_exit=(0|18|19)$' result.log
fi
