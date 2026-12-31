#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/port/scripts"
cp "$root/build.sh" "$tmp/port/"
cd "$tmp/port"
cat >scripts/phone162.py <<'PY'
import sys
print(*sys.argv[1:], sep="\n")
PY
./build.sh |grep -q '^panther-'
./build.sh --all --build-id phone --inputs "$tmp/my inputs" --kernel-artifacts "$tmp/k" >trace
printf '%s\n' --build-id phone --inputs "$tmp/my inputs" --kernel-artifacts "$tmp/k" |cmp - trace
if ./build.sh --all --kernel-id stock-repro04 >log 2>&1; then exit 1; fi
grep -q 'incompatible' log
if ./build.sh --all --gn-only >log 2>&1; then exit 1; fi
if ./build.sh --all --build-id ../outside >log 2>&1; then exit 1; fi
if "$root/build.sh" --all --inputs "$tmp/missing" --build-id negative >log 2>&1; then exit 1; fi
grep -q 'private phone162 inputs' log
./build.sh --all --build-id dsmm --sync-developer-mode >trace
printf '%s\n' --build-id dsmm --sync-developer-mode |cmp - trace
