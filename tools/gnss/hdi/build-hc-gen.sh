#!/bin/bash
# Local host tool only. Never change the reference checkout.
set -euo pipefail
src=${1:?path to drivers/interface/tools/hc-gen}/src
out=${2:?hc-gen executable}
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/lexer.cpp "$tmp"/*.o; rmdir "$tmp"' EXIT
# libc++ on macOS may return 0 from ifstream::readsome before EOF.
grep -Fq 'auto size = src_.readsome(buffer_, BUFFER_SIZE);' "$src/lexer.cpp"
sed 's/src_\.readsome(buffer_, BUFFER_SIZE)/src_.read(buffer_, BUFFER_SIZE).gcount()/' "$src/lexer.cpp" > "$tmp/lexer.cpp"
export src tmp
printf '%s\0' "$src"/*.cpp |xargs -0 -P 4 -n 1 bash -euc '
    file=$1
    name=${file##*/}
    if [[ $name == lexer.cpp ]]; then file=$tmp/lexer.cpp; fi
    c++ -std=gnu++14 -DOS_UNIX -I"$src" -c "$file" -o "$tmp/${name%.cpp}.o"
' bash
c++ "$tmp"/*.o -o "$out"
