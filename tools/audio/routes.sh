#!/bin/sh
set -eu
target=${1:?HDC target}
case ${2:-} in '') flag=;; --silent) flag=-DCHECK_SPEAKER;; *) exit 2;; esac
cd "$(dirname "$0")/../.."
sdk=${OHOS_NATIVE_HOME:-"$HOME/Library/OpenHarmony/Sdk/23/native"}
mkdir -p out/p1-live
bin=out/p1-live/audio-routes${2:-}
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
    $flag -D_GNU_SOURCE -std=c11 -O2 -Wall -Wextra -Werror tools/audio/routes.c -o "$bin"
remote() { hdc -t "$target" shell "$1"; }
test "$(remote 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
dir=$(remote 'mktemp -d /data/local/tmp/aoc.XXXXXXXX' | tr -d '\r')
printf '%s\n' "$dir" |grep -Eq '^/data/local/tmp/aoc\.[A-Za-z0-9]{8}$'
trap 'remote "cd $dir && { for f in routes render idle.log stream.log controls.log; do if test -f \$f; then unlink \$f; fi; done; cd /; rmdir $dir; }"' EXIT
hdc -t "$target" file send "$bin" "$dir/routes" >&2
remote "sha256sum $dir/routes" |grep -q "^$(LC_ALL=C shasum -a256 "$bin" |cut -d' ' -f1) "
if test "${2:-}" = --silent; then
    render=out/p1-live/silent-render
    "$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
        -Wall -Wextra -Werror -O2 tools/audio/render.c -lohaudio -o "$render"
    hdc -t "$target" file send "$render" "$dir/render" >&2
    remote "sha256sum $dir/render" |grep -q "^$(LC_ALL=C shasum -a256 "$render" |cut -d' ' -f1) "
    result=$(remote "dir=$dir
$(cat tools/audio/speaker-device.sh)")
    printf '%s\n' "$result"
    printf '%s\n' "$result" | python3 tools/audio/speaker.py /dev/stdin >&2
else
    remote "chmod 700 $dir/routes && $dir/routes && echo COMPLETE"
fi
