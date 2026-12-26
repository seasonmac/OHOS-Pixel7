#!/bin/bash
set -eu
ndk=${ANDROID_NDK_HOME:-"$HOME/Library/Android/sdk/ndk/30.0.16248370"}
host=${NDK_HOST_TAG:-darwin-x86_64}
cc="$ndk/toolchains/llvm/prebuilt/$host/bin/aarch64-linux-android35-clang"
case "${GNSS_BROKER_TEST_SECONDS:-60}" in
    60) limit=-UGNSS_TEST_LIMIT_8S ;;
    8) limit=-DGNSS_TEST_LIMIT_8S ;;
    *) echo 'GNSS_BROKER_TEST_SECONDS must be 8 or 60' >&2; exit 2 ;;
esac
"$cc" "$limit" -std=c11 -Wall -Wextra -Werror -O2 -s "$(dirname "$0")/gps_client.c" -ldl -llog -o "${1:?output executable}"
LC_ALL=C shasum -a256 "$1"
