#!/usr/bin/env bash
# Linux. Compile into an isolated checkout before assembling any image.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
id=${1:?build ID}
qwen=${2:?absolute path to the matching SDK-built libsa30_qwen.so}
[[ "$id" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ && "$qwen" = /* && -f "$qwen" ]]
tree="$root/.build/openharmony"
out="$tree/out/panther"
run="$root/out/$id"
if [[ ${3:-} == --resume-components ]]; then
    (cd "$out/packages/phone/images" && sha256sum -c "$run/openharmony/images.sha256")
    cmp "$run/openharmony/manifest.xml" baselines/openharmony.xml
else
    [[ $# == 2 && ! -e "$run" && ! -e "$tree/out" ]] || {
        echo 'Use a new build ID and a clean isolated tree without out/.' >&2
        exit 1
    }
    ./build.sh --build-id "$id"
fi
logs=$(mktemp -d "$run/components.XXXXXXXX")
echo "Component logs $logs"
bash scripts/build-panther-kernel.sh >"$logs/kernel.log" 2>&1
core=p0-${logs##*.}
python3 ports/phone/build_components.py "$out" --work "$core" >"$logs/core.log" 2>&1
bash ports/phone/graphics.sh "$out" >"$logs/graphics.log" 2>&1
bash ports/phone/service.sh "$out" "$qwen" >"$logs/service.log" 2>&1
bash ports/phone/policy/check_policy.sh "$out" >"$logs/policy.log" 2>&1
policy=$(sed -n 's/^verified //p' "$logs/policy.log")
[[ "$policy" == p0-policy.*/policy.* ]]
python3 ports/phone/stage.py "$out" "$out/$core" "$(tail -1 "$logs/service.log")" \
    "$out/$policy" "$logs/graphics.log" "$logs/stage"
echo "Staged components $logs/stage"
