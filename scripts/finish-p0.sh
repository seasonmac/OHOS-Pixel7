#!/usr/bin/env bash
# Run on the SDK host with the isolated Linux build products.
set -euo pipefail
export LC_ALL=C
root=$(cd "$(dirname "$0")/.." && pwd)
id=${1:?new image build ID}
packages=$(cd "${2:?packages/phone}" && pwd)
stage=$(cd "${3:?stage directory from compile-p0.sh}" && pwd)
inputs=$(cd "${4:?boot and platform inputs}" && pwd)
kernel=$(cd "${5:?kernel artifacts}" && pwd)
pinned=$(cd "${6:?per-file inputs}" && pwd)
shift 6
extra=()
if [[ ${1:-} == --p0-comparison ]]; then
    extra=(--p0-comparison "$(cd "${2:?comparison directory}" && pwd)")
    shift 2
fi
if [[ ${1:-} == --dev-rs-sha256 ]]; then
    [[ ${2:-} =~ ^[a-f0-9]{64}$ ]]
    extra+=(--dev-rs-sha256 "$2")
    shift 2
fi
[[ $# == 0 ]]
[[ $id =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*$ && ! -e "$root/out/$id" ]]
mkdir -p "$root/.build"
work=$(mktemp -d "$root/.build/phone24.XXXXXXXX")
echo "Working directory $work"
cd "$work"
export OBJECTS="$stage/objects" MALI="$pinned/vendor/panther/libGLES_mali.so"
export CXX_SO="$packages/system/lib64/chipset-sdk-sp/libc++.so"
export PANTHER_ETC="${PANTHER_ETC:-$root/ports/phone/gpu-etc}"
export SDK="${SDK:-$HOME/Library/OpenHarmony/Sdk/23/native}"
bash "$root/performance/panther/native-vk/package_phone24.sh" --audit-files >gpu.log
cp -R "$stage/components" components
gpu=$(tail -1 gpu.log)
while read -r _ path; do
    dst=components$path
    mkdir -p "$(dirname "$dst")"
    if [[ -e $dst ]]; then cmp "$dst" "$gpu$path"; else cp "$gpu$path" "$dst"; fi
done <"$root/performance/panther/native-vk/tested.sha256"
python3 "$root/scripts/p0_filesystem.py" audit "$packages" components "$pinned" "$kernel/rfkill.ko" --audit || {
    [[ ${#extra[@]} -ge 2 && -s audit/provenance.json ]] || exit 1
    echo "Baseline comparison recorded in $work/audit/provenance.json" >&2
}
"$root/build.sh" --all --build-id "$id" --kernel-artifacts "$kernel" --inputs "$inputs" \
    --p0-files "$packages" "$work/components" "$pinned" ${extra[@]+"${extra[@]}"}
(cd "$root/out/$id/images" && shasum -a256 -c SHA256SUMS)
