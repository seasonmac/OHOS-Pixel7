set -eu
boot=$(cat /proc/sys/kernel/random/boot_id)
camera=$(pidof camera_service)
rs=$(pidof render_service)
test -n "$camera"
test -n "$rs"
echo "$boot" "$camera" "$rs"
sha256sum /system/lib64/chipset-sdk-sp/libsurface.z.so /system/lib64/ndk/libsync_fence.z.so
for i in 1 2 3 4 5; do
    echo ROUND "$i"
    ./fence-probe libsurface.z.so libsync_fence.z.so
    ./fence-first libsurface.z.so libnative_fence.so
    rc=0
    ./list || rc=$?
    echo list_rc="$rc"
    test "$rc" = 2
    test "$(pidof camera_service)" = "$camera"
    test "$(pidof render_service)" = "$rs"
done
test "$(cat /proc/sys/kernel/random/boot_id)" = "$boot"
echo DONE
