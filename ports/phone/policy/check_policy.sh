#!/bin/bash
# Reconstruct the exact developer build before adding a dedicated service domain.
set -eu
src=$(cd "$(dirname "$0")" && pwd)
cd "${1:?isolated out/panther}"
dest=$(mktemp -d p0-policy.XXXXXXXX)
cp "$src"/{file_contexts,service_contexts,sa30d.cil,compare_policy.py} "$src/../config/system/etc/init/sa30d.cfg" "$dest/"
orig=packages/phone/system/etc/selinux/targeted
cil=obj/base/security/selinux_adapter/developer
tools=clang_x64/thirdparty/selinux
test ! -L "$dest"
work=$(mktemp -d "$dest"/policy.XXXXXXXX)
python3 -m json.tool "$dest/sa30d.cfg" >/dev/null
printf '%s  %s\n' \
    c2513c2c3b3a5588e937d5924752f546f30dfa74320058572395bb34c868de78 "$orig/policy/policy.31" \
    9cc2ef2956a2a04b542e4b8eef4457bdd7eca0b86a330e5a018506a5b50b0f54 "$orig/contexts/file_contexts" \
    d771991acda25ec6b9297bca6e9ee73e7a1b75b82b00055ce59f8fb086fcfa1b "$orig/contexts/service_contexts" | sha256sum -c -
if grep -q '^65941[[:space:]]' "$orig/contexts/service_contexts"; then
    echo 'SA ID already in policy' >&2
    exit 1
fi
for f in packages/phone/{system,vendor}/etc/{passwd,group}; do
    if test -f "$f" && grep -q '^[^:]*:[^:]*:6594:' "$f"; then
        echo "UID or GID 6594 is in use in $f" >&2
        exit 1
    fi
done
compile_policy() {
    output=$1
    shift
    "$tools/secilc" "$cil/vendor.cil" "$cil/system.cil" "$@" -m -M true -G -c 31 -O -f /dev/null -o "$output"
}
compile_policy "$work/base.31"
cmp "$work/base.31" "$orig/policy/policy.31"
cmp "$work/base.31" "$cil/policy.31"
sha256sum "$work/base.31"
compile_policy "$work/policy.31" "$dest/sa30d.cil"
for n in base policy; do
    "$tools/checkpolicy" -b "$work/$n.31" -M -C -S -O -o "$work/$n.cil"
done
python3 -B "$dest/compare_policy.py" "$work"
for n in file_contexts service_contexts; do
    cat "$orig/contexts/$n" "$dest/$n" > "$work/$n"
done
LD_LIBRARY_PATH=clang_x64/thirdparty/pcre2:$tools "$tools/sefcontext_compile" \
    -p "$work/policy.31" -o "$work/checked.bin" "$work/file_contexts"
cp "$dest/sa30d.cfg" "$work/"
(cd "$work" && sha256sum policy.31 file_contexts service_contexts sa30d.cfg > SHA256SUMS && cat SHA256SUMS)
echo "verified $work"
