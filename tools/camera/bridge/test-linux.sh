#!/bin/bash
# Run packet validation against Linux AF_UNIX when the host lacks SOCK_SEQPACKET.
set -euo pipefail
export LC_ALL=C COPYFILE_DISABLE=1
tar -C "$(dirname "$0")/.." -cf - nv12.h nv12_fd.h nv12_test.cpp -C bridge deadline.h channel.h preview.h test_channel.cpp |
ssh -o BatchMode=yes "${1:?Linux build host}" '
set -eu
umask 077
w=$(mktemp -d)
cd "$w"
trap "rm -f nv12.h nv12_fd.h nv12_test.cpp test-nv12 deadline.h channel.h preview.h test_channel.cpp test-channel; rmdir \"$w\"" EXIT
tar -xf -
c++ -std=c++17 -Wall -Wextra -Werror -pthread test_channel.cpp -o test-channel
timeout 12 ./test-channel
echo LINUX_CHANNEL_OK
c++ -std=c++17 -Wall -Wextra -Werror nv12_test.cpp -o test-nv12
timeout 12 ./test-nv12
echo LINUX_NV12_OK'
