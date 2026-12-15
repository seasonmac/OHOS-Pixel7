#!/usr/bin/env bash
set -euo pipefail
image="$1"
readelf -h "$image" | grep -E 'Machine: +AArch64' >/dev/null
if readelf -l "$image" | grep INTERP >/dev/null; then
  printf 'Probe must not depend on a dynamic loader.\n' >&2
  exit 1
fi
readelf -sW "$image" | grep -E ' +main$' >/dev/null
