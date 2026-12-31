#!/bin/bash
# Private VM in its own process. Never bind a port or replace system libraries.
set -euo pipefail
umask 077
serial=${1:?USB target}
d=${2:?built probe directory}
out=${3:?new log directory}
mkdir "$out"
phone(){ hdc -t "$serial" shell "$1"; }
hash(){ LC_ALL=C shasum -a256 "$1"|cut -d' ' -f1; }
hdc list targets -v |awk -v s="$serial" '$1==s && $2=="USB" && $3=="Connected" {ok=1} END {exit !ok}'
phone 'param get ohos.boot.hardware'|grep -Eq '^panther *$'
identity(){
    phone 'cat /proc/sys/kernel/random/boot_id; pidof hdcd render_service; cd /system/lib64/platformsdk && sha256sum libark_tooling.so libark_inspector.z.so libark_jsruntime.so'
}
identity >"$out/start"
grep -q '^dfb159fc70e077f2caf4188a1777fec0a41a47fd293924da614fa85936317202  libark_tooling.so' "$out/start"
grep -q '^e49e8398a789bbd73ad9298919708f63a290927a23008e340e435fb646e46d57  libark_inspector.z.so' "$out/start"
grep -q '^eb3bd7a801aae19f9ba16d1bbef6c3d4e122636ef771de959e865e52fd06fce7  libark_jsruntime.so' "$out/start"
test "$(hash "$d/libark_tooling.so")" = be3af40c6610773a94ca23946a295fd60e796e1d36c961af551fcc7034e7dfac
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/arkvm.XXXXXXXX'|tr -d '\r')
[[ $dir =~ ^/data/local/tmp/arkvm\.[a-zA-Z0-9]{8}$ ]]
trap 'phone "cd $dir && { for f in probe workload.abc libark_tooling.so profile.json; do if test -f \$f; then unlink \$f; fi; done; cd /; rmdir $dir; }"' EXIT
for f in workload.abc probe libark_tooling.so; do
    hdc -t "$serial" file send "$d/$f" "$dir/$f" >/dev/null
    phone "sha256sum $dir/$f"|grep "^$(hash "$d/$f") " >>"$out/artifacts"
done
phone "chmod 700 $dir/probe"
for run in control 1 2 3; do
    path=$dir
    arg=$dir/workload.abc
    if [[ $run == control ]]; then path=/system/lib64/platformsdk; arg=control; fi
    phone "cd $dir && test ! -e profile.json && LD_LIBRARY_PATH=$path ./probe $path/libark_tooling.so $arg && echo DONE" >"$out/$run.log"
    grep -qx DONE "$out/$run.log"
    pid=$(sed -nE 's/^.*owner=([0-9]+) .*/\1/p' "$out/$run.log"|sort -u)
    [[ $pid =~ ^[0-9]+$ ]]
    phone "hilog -x -P $pid |grep -E 'WsServer OnMessage:|ProtocolHandler::SendResponse:|DFXJSNApi::(Start|Stop)CpuProfilerForInfo|SamplingProcessor::Run|StopDebug end' |sed 's/, vm = .*//'" >"$out/$run.events"
    if [[ $run != control ]]; then
        hdc -t "$serial" file recv "$dir/profile.json" "$out/$run.json"
        phone "cd $dir && unlink profile.json"
    fi
done
identity >"$out/end"
cmp "$out/start" "$out/end"
python3 ports/phone/ark/check_vm.py "$out"
