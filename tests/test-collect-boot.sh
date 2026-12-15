#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
cat > "$fixture/hdc" <<'HDC'
#!/usr/bin/env bash
if [[ "$*" == "list targets" ]]; then echo panther-test; exit 0; fi
[[ "$*" =~ __RC_([0-9a-f]+)_ ]] || exit 1
nonce=${BASH_REMATCH[1]}
cmd="$*"
case "${cmd%%;*}" in
  *'cat /proc/uptime') echo '43.1 32.7' ;;
  *'readlink /proc/1/exe') printf '/bin/init\n' ;;
  *'param get const.ohos.fullname') printf 'OpenHarmony-7.0.0.39\n' ;;
  *'cat /proc/sys/kernel/random/boot_id') printf '00000000-1111-2222-3333-444444444444\n' ;;
  *'cat /vendor/etc/ohos7-build-id') printf '%s\n' "${TEST_MARKER:-alpha}" ;;
  *'cat /proc/mounts') printf '/dev/a /usr ext4 ro 0 0\n/dev/b /vendor ext4 ro 0 0\n/dev/c /data ext4 rw 0 0\n' ;;
  *'hidumper -ls') printf 'AbilityManagerService\n' ;;
  *) exit 1 ;;
esac
echo "__RC_${nonce}_0"
HDC
chmod +x "$fixture/hdc"
export HDC_BIN="$fixture/hdc"
cd "$fixture"
mkdir scripts
cp "$root/scripts/collect-boot.sh" scripts/

collect() {
  bash scripts/collect-boot.sh --target panther-test --build-id alpha --run "$1"
}
collect 1
test -s out/alpha/evidence/boot-1/boot_id.txt
if collect 2 > "$fixture/result" 2>&1; then
  printf 'duplicate boot ID accepted\n' >&2
  exit 1
fi
grep -E 'Boot ID (was )?already recorded' "$fixture/result"
if TEST_MARKER=beta collect 2 > "$fixture/result" 2>&1; then
  printf 'incorrect build ID accepted\n' >&2
  exit 1
fi
grep -F 'Unexpected build marker' "$fixture/result"
test ! -e out/alpha/evidence/boot-2
