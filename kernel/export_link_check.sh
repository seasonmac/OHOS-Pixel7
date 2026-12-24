#!/usr/bin/env bash
# Private link directory from check_codesign.py --link-dir. Never export a private key.
set -euo pipefail
umask 077
cd "${1:?expected link directory}/obj"
test "$(cat include/config/kernel.release)" = 6.1.162-android14-11-panther-ohos61
sha256sum -c <<'SUMS'
ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312  Module.symvers
36aa8309f75e5ae47792268c44d3c087b30c5dc4ffca1add64480fe11c64ec05  .config
SUMS
for sym in code_sign_init code_sign_ioctl fsverity_ioctl_enable_code_sign get_developer_mode_state; do
  grep -q " [Tt] $sym$" System.map
done
if tail -c 28 net/rfkill/rfkill.ko | grep -q 'Module signature appended'; then
  echo 'Expected an unsigned build-tree module' >&2
  exit 1
fi
mkdir ../artifacts
cp .config ../artifacts/panther.config
cp Module.symvers arch/arm64/boot/Image.lz4 certs/signing_key.x509 include/config/kernel.release ../artifacts/
scripts/sign-file sha1 certs/signing_key.pem certs/signing_key.x509 net/rfkill/rfkill.ko ../artifacts/rfkill.ko
cd ../artifacts
sha256sum Image.lz4 Module.symvers kernel.release panther.config rfkill.ko signing_key.x509 > SHA256SUMS
sha256sum -c SHA256SUMS
