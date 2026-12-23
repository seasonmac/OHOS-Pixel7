#!/bin/bash
set -euo pipefail
work=$(cd "$(dirname "$0")" && pwd)
cd "$HOME/github/pixel7-ohos-port/ohos7/.build/codex-r54-kernel"
pre=$HOME/github/pixel7-ohos-port/kernel/prebuilts
export PATH=$pre/clang/host/linux-x86/clang-r487747c/bin:$pre/kernel-build-tools/linux-x86/bin:$PATH
kt=$pre/kernel-build-tools/linux-x86
export HOSTCFLAGS="-I$kt/include"
export HOSTLDFLAGS="-L$kt/lib64 -Wl,-rpath,$kt/lib64"
export LIBRARY_PATH=$kt/lib64
export ARCH=arm64 LLVM=1 LOCALVERSION=-android14-11-panther-ohos61
s=$work/src
o=$work/obj
echo '851e71292643e294fc97abed8766c3e8bcd6e3f93359feca811f5ca65a3fe63a  obj-web140/arch/arm64/boot/Image.lz4' | sha256sum -c -
if [ ! -e "$s" ]; then
    cp -a --reflink=auto src "$s"
    mkdir "$o"
    cp obj-web140/{.config,.version,abi_symbollist.raw} "$o/"
fi
if ! grep -q 'cmd == TIOCGWINSZ' "$s/drivers/accesstokenid/access_tokenid.c"; then
    patch -d "$s" --fuzz=0 -p1 < "$work/token-tty.patch"
fi
make -C "$s" O="$o" olddefconfig
cmp obj-web140/.config "$o/.config"
make -C "$s" O="$o" -j24 drivers/accesstokenid/access_tokenid.o
make -C "$s" O="$o" -j24 Image.lz4 modules
diff <(awk '{print $2,$1}' obj-web140/Module.symvers |sort) <(awk '{print $2,$1}' "$o/Module.symvers"|sort)
sha256sum "$o/arch/arm64/boot/Image.lz4"
# rfkill exports protected symbols. Ship it with the kernel that trusts this certificate.
"$o/scripts/sign-file" sha1 "$o/certs/signing_key.pem" "$o/certs/signing_key.x509" \
    "$o/net/rfkill/rfkill.ko" "$work/rfkill.ko"
sha256sum "$work/rfkill.ko"
