#!/usr/bin/env bash
# Run on the Mac against a private copy of the matching incremental build.
set -euo pipefail
export LC_ALL=C COPYFILE_DISABLE=1
src=$(cd "$(dirname "$0")" && pwd)
objects=$(env -u MALI -u MALI_OHOS -u CXX_SO -u PANTHER_ETC bash "$src/build_sources.sh" | tee /dev/stderr | tail -n1)
OBJECTS="$objects" bash "$src/package_local.sh"
