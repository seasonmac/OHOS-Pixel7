#!/system/bin/sh
# Run from a private staging directory. Never start gpsd or lhd here.
set -eu
dir=$(pwd -P)
hash=$(sha256sum "$dir/gps.default.so")
if [ "${hash%% *}" != f05eb0d304642126e0161094a5dca6dc2aa0b1d17c3aef5b34565d0fbde41660 ]; then
    echo 'unexpected gps.default.so' >&2
    exit 3
fi
unset LD_PRELOAD
export LD_LIBRARY_PATH=/vendor/panther_usf
exec /vendor/bin/panther_usf/linker64 "$dir/gps-table" "$dir/gps.default.so"
