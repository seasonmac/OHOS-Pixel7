#!/bin/bash
# Read the dependency set of the actual panther CameraHostService compilation.
set -euo pipefail
export LC_ALL=C
dst=${1:?new OHOS camera header tree}
mkdir -p "$(dirname "$dst")"
mkdir "$dst"
ssh -o BatchMode=yes "${OHOS_BUILD_HOST:-season@100.78.72.9}" 'cd ~/github/OHOS-Pixel7-repro/.build/p0-1223/clean/.build/openharmony && bash -s' <<'SH' | tar xf - -C "$dst"
set -euo pipefail
export LC_ALL=C
p=obj/drivers/peripheral/camera/hdi_service/v1_0
deps=$(cd out/panther
    ../../prebuilts/build-tools/linux-x86/bin/ninja -w dupbuild=warn -t deps \
        "$p/src/camera_host_service_1.0/camera_host_service.o" \
        "obj/drivers/peripheral/camera/interfaces/hdi_ipc/camera_host_service_1.0/camera_host_driver.o" 2>/dev/null |
    sed -n -e 's@^    \.\./\.\./@@p' -e 's@^    gen/@out/panther/gen/@p')
test -n "$deps"
{
    printf '%s\n' "$deps" "out/panther/$p/camera_host_service_1.0.ninja"
    find drivers/interface/camera/metadata/include drivers/peripheral/camera/vdi_base/interfaces -name '*.h'
} | sort -u | tar -cf - -T -
SH
