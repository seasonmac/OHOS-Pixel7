#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
if bash "$root/scripts/build-ohos.sh" --source /missing --build-id ../unscoped > "$log" 2>&1; then
  printf 'invalid build ID was accepted\n' >&2
  exit 1
fi
grep -Fx 'Invalid build ID: ../unscoped' "$log" || { cat "$log"; exit 1; }
