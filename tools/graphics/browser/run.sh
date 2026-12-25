#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=${1:?USB serial}
out=${2:?new output directory}
action=${BROWSER_WAKE_ACTION:-relaunch}
case "$action" in swipe|relaunch) ;; *) exit 2;; esac
mkdir "$out"
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test -z "$(phone 'pidof com.ohos.browser'|tr -d '[:space:]')"
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
src=tools/graphics/browser
python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' < "$src/page.html" > "$out/page.inc"
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror \
    -I"$out" -DWEBGL_RESUME -O2 performance/panther/native-vk/egl/webgl.c -o "$out/webgl"
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/webgl.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/webgl\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -f $dir/webgl $dir/events $dir/device.sh; rmdir $dir"' EXIT
send() {
    hdc -t "$target" file send "$1" "$dir/$2"
    phone "sha256sum $dir/$2"|grep -F "$(LC_ALL=C shasum -a 256 "$1"|cut -d' ' -f1)"
}
send "$out/webgl" webgl
send "$src/device.sh" device.sh
phone "cd $dir && chmod 700 webgl && sh device.sh $action" >"$out/run.log"
cut -c1-90 "$out/run.log" |tail -24
grep -qx DONE "$out/run.log"
python3 "$src/check.py" "$out/run.log"
