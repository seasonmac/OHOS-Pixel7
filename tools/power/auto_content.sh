#!/bin/bash
# Use with a newly installed, disposable stock DevProbe and the auto.cpp executable.
set -euo pipefail
export LC_ALL=C
target=${1:?panther serial}
bin=${2:?auto-test}
delay=${3:?1 for black, 5 for white}
log=${4:?new capture path}
[[ $delay == 1 || $delay == 5 ]] && test ! -e "$log" || exit 2
phone() { hdc -t "$target" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'sha256sum /system/lib64/platformsdk/libdisplaymgr.z.so' |grep '^173f75fa13a86d8558f2fecd2e1192d6e3c012aa9f28d5f1aa36debb7fd43a2e '
before=$(phone 'hidumper -s DisplayPowerManagerService')
grep -q 'Auto Adjust Brightness: OFF' <<<"$before"
grep -q 'Display Id=0 State=0 .* Brightness=179$' <<<"$before"
if grep -q 'OverrideBrightness' <<<"$before"; then exit 1; fi
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/feedback.XXXXXXXX'|tr -d '\r')
[[ "$dir" =~ ^/data/local/tmp/feedback\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$target" file send "$bin" "$dir/probe" >/dev/null
phone "sha256sum $dir/probe"|grep -F "$(shasum -a 256 "$bin"|cut -d' ' -f1)"
phone "set -e
chmod 700 $dir/probe
cat /proc/sys/kernel/random/boot_id
aa force-stop org.panther.devprobe
trap 'aa force-stop org.panther.devprobe; power-shell suspend' EXIT
power-shell wakeup
sleep 1
aa start -b org.panther.devprobe -a EntryAbility --ps probe optical
sleep $delay
p=\$(pidof org.panther.devprobe)
test -n \"\$p\"
echo pid=\$p
echo start=\$(cut -d' ' -f1 /proc/uptime)
$dir/probe --trial | while IFS= read -r row; do
    date '+sample=%m-%d %H:%M:%S.%3N'
    echo \"\$row\"
done
echo end=\$(cut -d' ' -f1 /proc/uptime)
if [ $delay -eq 1 ]; then sleep 2; fi
hilog -x -P \"\$p\" -T DevProbe |grep -E 'opt |load status'
hidumper -s DisplayPowerManagerService
hidumper -s SensorService -a '-o' |grep -o 'sensorType:[A-Z ]*'" >"$log"
grep -qx 't=0 auto=0 setting=179 device=179 panel=2521' "$log"
grep -q 'opt stop 4' "$log"
grep -q 'SuspendDevice' "$log"

log="$(cd "$(dirname "$log")" && pwd)/$(basename "$log")"
cd "$(dirname "$0")/../.."
python3 -c 'from pathlib import Path
import sys
from tools.power.auto_content import paired
print(paired(Path(sys.argv[1]).read_text(), int(sys.argv[2]) // 5))' "$log" "$delay"
