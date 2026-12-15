#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
result="$(mktemp)"
trap 'rm -f "$result"' EXIT

if bash "$root/scripts/build-kernel.sh" --source /not-present --mode stock --build-id ../unsafe > "$result" 2>&1; then
  printf 'invalid build ID unexpectedly accepted\n' >&2
  exit 1
fi
grep -Fx 'Invalid build ID: ../unsafe' "$result" || { cat "$result"; exit 1; }

if bash "$root/scripts/build-kernel.sh" --source /not-present --mode stock --build-id valid > "$result" 2>&1; then
  printf 'missing source tree unexpectedly accepted\n' >&2
  exit 1
fi
grep -Fx 'Kernel source directory does not exist: /not-present' "$result" || { cat "$result"; exit 1; }
