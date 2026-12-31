#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
target=${1:?pass panther serial}
panel=0
motion=0
case ${2:-} in
    '') cycle=0 ;;
    --hs90) cycle=0; panel=2 ;;
    --hs90-motion) cycle=0; panel=2; motion=1 ;;
    --trace-panel) cycle=0; panel=1 ;;
    --cycle-op) cycle=1 ;;
    *) exit 2 ;;
esac
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'umask 077; mktemp -d /data/local/tmp/cadence.XXXXXX' | tr -d '\r')
printf '%s\n' "$dir" | grep -Eq '^/data/local/tmp/cadence\.[A-Za-z0-9]{6}$'
test "${#dir}" = 30
trap 'remote "cd $dir && { rm -f mode; cd /; rmdir $dir; }"' EXIT
for app in mode; do
    file=out/p1-live/$app
    hash=$(LC_ALL=C shasum -a 256 "$file" | cut -d' ' -f1)
    test -n "$hash"
    hdc -t "$target" file send "$file" "$dir/$app"
    remote "sha256sum $dir/$app" | grep -q "^$hash "
done
run=$(cat tools/graphics/irq-device.sh)
if test "$panel" = 2; then run=$(cat tools/graphics/panel-hs90.sh); fi
remote "cycle=$cycle
panel=$panel
motion=$motion
$(cat tools/graphics/panel-device.sh)
dir=$dir
$run"
