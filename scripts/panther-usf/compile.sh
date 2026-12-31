#!/bin/bash
set -eu
cd "$(dirname "$0")"
: "${PANTHER_USF_INPUT:?set private directory for USF inputs}"
mkdir -p "$PANTHER_USF_INPUT/panther_usf" "$PANTHER_USF_INPUT/bin/panther_usf"
aarch64-linux-android35-clang++ -static-libstdc++ -std=c++17 -O2 -fno-rtti -fno-exceptions -Wall -Werror \
    -Wl,--build-id=sha1 -s bridge.cpp -ldl -o "$PANTHER_USF_INPUT/bin/panther_usf/bridge"
printf '+/\nloaded=1\n' >"$PANTHER_USF_INPUT/panther_usf/ready.reg"
(cd "$PANTHER_USF_INPUT" && shasum -a 256 -c "$OLDPWD/../../baselines/panther-usf.sha256")
