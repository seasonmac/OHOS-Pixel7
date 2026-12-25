#!/bin/bash
# Run packet validation against Linux AF_UNIX when the host lacks SOCK_SEQPACKET.
set -euo pipefail
export LC_ALL=C COPYFILE_DISABLE=1
tar -C "$(dirname "$0")" -cf - channel.h test_channel.cpp |
ssh -o BatchMode=yes "${1:?Linux build host}" '
set -eu
umask 077
w=$(mktemp -d)
cd "$w"
trap "rm -f channel.h test_channel.cpp test-channel; rmdir \"$w\"" EXIT
tar -xf -
c++ -std=c++17 -Wall -Wextra -Werror -pthread test_channel.cpp -o test-channel
timeout 12 ./test-channel
echo LINUX_CHANNEL_OK'
