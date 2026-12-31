#!/usr/bin/env bash
# Build the phone's 6.1.162 kernel and its paired rfkill module for the complete phone image.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$root"
rev=9dd05ae3a1de70a3b231f48aee1f20aad654bd7b
tree=fc556807582f4e8cdf77719548746712b932c84a
cache="$root/.build/download/common"
[[ -d .build/openharmony/kernel/linux/linux-6.6/drivers/accesstokenid ]] || {
  echo 'Prepare the isolated OpenHarmony checkout first' >&2; exit 2; }
pre="$root/.build/pantah-stock/prebuilts"
kt=$pre/kernel-build-tools/linux-x86
clang=$pre/clang/host/linux-x86/clang-r487747c
[[ -x $clang/bin/clang && -x $kt/bin/lz4 ]] || {
  echo 'Prepare the pinned pantah-stock toolchain first' >&2; exit 2; }
mkdir -p .build/download
exec 7>.build/kernel-common.lock
flock -n 7 || exit 1
if [[ ! -d $cache/.git ]]; then
  git init -q "$cache"
fi
if ! git -C "$cache" cat-file -e "$tree^{tree}" 2>/dev/null; then
  git -C "$cache" fetch --depth=1 https://android.googlesource.com/kernel/common "$rev"
  [[ $(git -C "$cache" rev-parse 'FETCH_HEAD^{tree}') == "$tree" ]]
fi
work=$(mktemp -d "$root/.build/gki.XXXXXXXX")
echo "Kernel work directory: $work"
cd "$work"
mkdir src obj
git -C "$cache" archive "$tree" | tar xf - -C src
python3 -E "$root/kernel/port_token.py"
python3 -E "$root/kernel/port_xattr.py"
patch -d src --fuzz=0 -p1 < "$root/kernel/token-tty.patch"
cp "$root/kernel/panther.config" obj/.config
cp "$root/kernel/abi_symbollist.raw" obj/
export PATH="$clang/bin:$kt/bin:$PATH" ARCH=arm64 LLVM=1 LOCALVERSION=-android14-11-panther-ohos61
export HOSTCFLAGS="-I$kt/include" HOSTLDFLAGS="-L$kt/lib64 -Wl,-rpath,$kt/lib64" LIBRARY_PATH="$kt/lib64"
make -C src O="$work/obj" olddefconfig
cmp obj/.config "$root/kernel/panther.config"
make -C src O="$work/obj" -j"${JOBS:-8}" Image.lz4 modules
[[ $(cat obj/include/config/kernel.release) == 6.1.162-android14-11-panther-ohos61 ]]
echo "ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312  obj/Module.symvers" | sha256sum -c -
mkdir artifacts
cp obj/.config artifacts/panther.config
cp obj/include/config/kernel.release artifacts/
# Keep the signing key private. Export only the matching public certificate.
cp obj/certs/signing_key.x509 artifacts/
cp obj/arch/arm64/boot/Image.lz4 obj/Module.symvers artifacts/
obj/scripts/sign-file sha1 obj/certs/signing_key.pem obj/certs/signing_key.x509 \
    obj/net/rfkill/rfkill.ko artifacts/rfkill.ko
(cd artifacts && sha256sum Image.lz4 Module.symvers rfkill.ko panther.config kernel.release signing_key.x509 > SHA256SUMS)
echo "Kernel artifacts: $work/artifacts"
