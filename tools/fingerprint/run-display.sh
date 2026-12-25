#!/bin/bash
# Read the panel selector only. No storage proxy, TA, input or fingerprint device.
set -euo pipefail
export LC_ALL=C
serial=${1:?USB serial}
work=${2:?build-display output directory}
phone() { hdc -t "$serial" shell "$1" |tr -d '\r'; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware' |tr -d '[:space:]')" = panther
python3 - "$work/storage.tar" <<'CHECK'
import re, sys, tarfile
with tarfile.open(sys.argv[1]) as archive:
    seen = set()
    for f in archive:
        if not f.isfile() or f.name in seen or not re.fullmatch(
                r'fp-display|goodix-display|linker64|SHA256SUMS|[a-zA-Z0-9_@.+-]+\.so', f.name):
            raise ValueError(f.name)
        seen.add(f.name)
    if not {'fp-display', 'goodix-display', 'linker64', 'SHA256SUMS', 'libgf_hal.so'} <= seen:
        raise ValueError('incomplete display stage')
CHECK
hash=$(shasum -a256 "$work/storage.tar" |cut -d' ' -f1)
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/fpdisplay.XXXXXXXX')
[[ $dir =~ ^/data/local/tmp/fpdisplay\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && rm -f storage.tar *.so SHA256SUMS linker64 fp-display goodix-display && cd / && rmdir $dir && echo CLEAN" |grep -qx CLEAN' EXIT
hdc -t "$serial" file send "$work/storage.tar" "$dir/storage.tar"
phone "set -eu
cd $dir
sha256sum storage.tar |grep '^$hash '
tar xf storage.tar
sha256sum -cs SHA256SUMS
chown 0:1000 . *.so linker64 goodix-display
chmod 750 . linker64 goodix-display
chmod 640 *.so
chmod 700 fp-display
cat /proc/sys/kernel/random/boot_id
unset LD_PRELOAD LD_LIBRARY_PATH
timeout 30 ./fp-display
echo DISPLAY_OK" |tee "$work/display.log"
grep -qx 'hal_display_type=7' "$work/display.log"
grep -qx 'static_config display_type=7 x=540 y=1713 radius_px=100' "$work/display.log"
grep -qx DISPLAY_OK "$work/display.log"
