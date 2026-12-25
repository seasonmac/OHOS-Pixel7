#!/bin/bash
# Run only with authorization for a temporary isolated receiver session.
set -euo pipefail
serial=${1:?USB serial}
d=${2:?private CP2A inputs}
seconds=${3:-10}
adapter=${GNSS_ADAPTER:-0}
diag=${GNSS_DIAG:-0}
[[ $diag == 0 || $diag == 1 ]] || { echo 'GNSS_DIAG must be 0 or 1' >&2; exit 2; }
[[ $adapter == 0 || $adapter == 1 ]] || { echo 'GNSS_ADAPTER must be 0 or 1' >&2; exit 2; }
[[ $seconds =~ ^([1-9]|[1-5][0-9]|60)$ ]] || { echo 'duration must be 1 to 60 seconds' >&2; exit 2; }
bash tools/gnss/build-session.sh "$d" "$adapter"
phone() { hdc -t "$serial" shell "$1"; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected"{ok=1} END{exit !ok}'
test "$(phone 'param get ohos.boot.hardware'|tr -d '[:space:]')" = panther
test "$(phone 'uname -r')" = 6.1.162-android14-11-panther-ohos61
if [[ $adapter == 1 ]]; then
    phone 'sha256sum /vendor/lib64/libgnss_interface_service_2.0.z.so' |grep '^6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d '
fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gps.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/gps\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "rm -rf $dir"' EXIT
hash=$(LC_ALL=C shasum -a256 "$d/gps.tar"|cut -d' ' -f1)
hdc -t "$serial" file send "$d/gps.tar" "$dir/gps.tar"
phone "sha256sum $dir/gps.tar"|grep "^$hash "
phone "export duration=$seconds adapter=$adapter diag=$diag; cd $dir && tar xf gps.tar && chmod 700 runner || exit 1; $(cat tools/gnss/session-control.sh)" |tee "$d/session.log"
for mark in ISOLATED STOPPED RESTORED; do grep -qx "$mark" "$d/session.log"; done
python3 tools/gnss/session_result.py "$d/session.log" --adapter "$adapter"
