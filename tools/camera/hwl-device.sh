set -eu
state() {
    cat /proc/sys/kernel/random/boot_id
    pidof camera_service
    pidof render_service
}
grep -Eq '^androidboot\.hardware\.platform[[:space:]]*=[[:space:]]*"gs201"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.revision[[:space:]]*=[[:space:]]*"MP1[.]0"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.hardware[[:space:]]*=[[:space:]]*"panther"[[:space:]]*$' /proc/bootconfig
grep -Eq '^androidboot\.hw\.soc\.rev[[:space:]]*=[[:space:]]*"2"[[:space:]]*$' /proc/bootconfig
before=$(state)
echo "$before"
unset LD_PRELOAD
cd stage
sha256sum -cs SHA256SUMS
cd ..
if [ -f ../hwl-config.tar ]; then
    umask 022
    tar xf ../hwl-config.tar
    test -f apex/com.google.pixel.camera.hal/etc/lib64/camera/panther_fallback_map.binarypb
fi
mkdir -p vendor/panther
mv stage/*.so vendor/panther/
cp /vendor/panther/*.so vendor/panther/
if test -f ../offline-sensor.so; then
    cp ../offline-sensor.so vendor/panther/
fi
chmod 755 . vendor vendor/panther
if test -f ../hwl-edge.tar; then
    tar xf ../hwl-edge.tar
    test -f vendor/panther/libgxp.so
    test -f vendor/panther/libedgetpu_util.so
fi
if [ -f ../hwl-allocator.so ]; then
    sha256sum vendor/panther/libui.so | grep '^bb0a86ca415dbd2ea0f14b8967dc80e8233fb10fde4748b833e38bb8d64ddc5b '
    sha256sum vendor/panther/android.hardware.graphics.allocator-V2-ndk.so | grep '^2094c29d6228b55b7585db989583a9d0f0635c10a14fe892cf1a7ce6842bb2c9 '
    cp ../hwl-allocator.so ../mapper.pixel.so ../arm.graphics-V1-ndk.so \
        ../android.hardware.graphics.allocator-aidl-impl.so vendor/panther/
fi
if [ -f ../hwl-compiler.so ]; then
    cp ../hwl-compiler.so ../libedgetpu_tflite_compiler.so ../libandroid.so vendor/panther/
    mkdir -p data/vendor/edgetpu/cache
    chmod 755 data data/vendor
    chmod 700 data/vendor/edgetpu data/vendor/edgetpu/cache
    chown 65534:65534 data/vendor/edgetpu data/vendor/edgetpu/cache
fi
chmod 644 vendor/panther/*.so
if [ "$mode" = --mali ] || [ "$mode" = --janeiro ]; then
    mali_dev=$(cat /sys/class/misc/mali0/dev)
    echo "$mali_dev" |grep -Eq '^10:[0-9]+$'
    echo "hwl mali sysfs=$mali_dev"
    sha256sum vendor/panther/libGLES_mali.so | grep '^4bb1d10720a01cdd6f3a623a7b8dbe7506cc34e0ace80cd35d56430f268a80d4 '
    ln -s libGLES_mali.so vendor/panther/libOpenCL.so
    mkdir -p vendor/lib64/egl system/lib64
    chmod 755 vendor/lib64 vendor/lib64/egl system system/lib64
    ln -s ../../panther/libGLES_mali.so vendor/lib64/egl/libGLES_mali.so
    for lib in libEGL.so libGLESv2.so libGLESv1_CM.so; do
        if [ -f "vendor/panther/$lib" ]; then
            ln -s "../../vendor/panther/$lib" "system/lib64/$lib"
        fi
    done
fi
chmod 700 ../hwl
if [ -n "$mode" ]; then
    test -d /sys/module/lwis
    sha256sum /vendor/modules/lwis.ko | grep '^82ba03bfcef4a31aa2c13f2451f16962af79c784254cd856c02b952c985b7735 '
    test "$(ls -1 /sys/class/lwis | wc -l)" -eq 24
    test "$(ls -1 /dev/lwis-* | wc -l)" -eq 24
fi
if [ "${bridge_binder:-0}" = 1 ]; then
    test "$bridge_driver:$bridge_preview:$bridge_repeat" = 1:8:1
    test -f ../camera-pair && test -f ../probe
    chmod 700 ../camera-pair
    sha256sum /vendor/lib64/liballocator_service_1.4.z.so |grep '^e522fef19bcb945f1d90f52d268fe72cd52e6ca549d6b4cbf5f239ebb0250782 '
fi
if [ "${bridge_driver:-0}" = 1 ]; then
    case "${bridge_preview:-0}:${bridge_repeat:-0}" in
        1:0) driver_action=driver-cp2a ;;
        8:1) driver_action=driver-cp2a-repeat ;;
        *) exit 1 ;;
    esac
    sha256sum /vendor/lib64/libcamera_host_service_1.0.z.so |grep '^b9987448b91eb4c42969bc588c32adf42b0593479d70b1d06dcf09dd2387166b '
    mv ../camera_host_config.hcb .
    chmod 644 camera_host_config.hcb
fi
if [ "${bridge_kit:-0}" = 1 ]; then
    test "$bridge_driver:$bridge_preview:$bridge_repeat:$bridge_binder" = 1:8:1:0
    test ! -e /vendor/etc/hdfconfig/camera_host_config.hcb
    test ! -e /vendor/lib64/libpanther_camera_vdi.z.so
    test -z "$(pidof camera_host org.panther.devprobe || true)"
    bm dump -a | grep -Eq '^[[:space:]]*org.panther.devprobe$'
    . ../kit-device.sh
    sha256sum /system/lib64/chipset-sdk-sp/libhdf_host.z.so | grep '^5d2ee26242ea481df6ddd261ed326c72b5cb91e81fff79d9898188587fb7010f '
    chmod 700 ../probe
    driver_action=kit-cp2a
    kit_probe() {
        LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk ../probe "$1"
    }
    kit_probe absent
fi
if [ "$mode" = --janeiro ]; then
    . ../janeiro-device.sh
    if [ -f ../gxp-device.sh ]; then
        . ../gxp-device.sh
    fi
fi
rc=0
if [ -f ../probe ]; then
    test "$mode" = --janeiro
    chmod 700 ../probe
    mv ../libpanther_camera_vdi.z.so .
    chmod 644 libpanther_camera_vdi.z.so
    unset LD_LIBRARY_PATH
    action=session
    if [ "${bridge_config:-0}" = 1 ]; then action=stream; fi
    if [ "${bridge_preview:-0}" = 1 ]; then action=preview; fi
    if [ "${bridge_preview:-0}" = 8 ]; then action=burst; fi
    if [ "${bridge_repeat:-0}" = 1 ]; then action=repeat; fi
    if [ "${bridge_kit:-0}" = 1 ]; then
        LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk ../probe kit-cp2a >../kit.log 2>&1 &
    elif [ "${bridge_binder:-0}" = 1 ]; then
        ../camera-pair cp2a-repeat 2>&1 &
    elif [ "${bridge_driver:-0}" = 1 ]; then
        LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk ../probe "$driver_action" 2>&1 &
    else
        ../probe "$action" 2>&1 &
    fi
else
    LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$PWD/../hwl" $mode 2>&1 &
fi
probe=$!
if [ "${bridge_kit:-0}" = 1 ]; then
    remaining=34
    while kill -0 "$probe" 2>/dev/null && [ "$remaining" -gt 0 ]; do
        if grep -qx 'hdf_camera=1 total=14' ../kit.log && grep -qx 'kit_ready=cp2a' ../kit.log; then
            kit_app || echo app_failed=1
            break
        fi
        sleep 1
        remaining=$((remaining - 1))
    done
fi
sleep 2
if [ -r /proc/$probe/wchan ]; then
    for t in /proc/$probe/task/*; do
        echo "hwl wait $(cat "$t/comm" 2>/dev/null) $(cat "$t/wchan" 2>/dev/null)"
    done
fi
wait "$probe" || rc=$?
if [ "${bridge_kit:-0}" = 1 ]; then
    cat ../kit.log
    kit_result || echo app_failed=1
    kit_probe absent || rc=58
fi
echo "hwl exit=$rc"
if [ -n "$mode" ]; then
    LD_LIBRARY_PATH=/vendor/panther /vendor/panther/linker64 "$PWD/../hwl" --check-lwis 2>&1
    test -z "$(ls -A dev)"
fi
test "$before" = "$(state)"
if [ "$mode" = --janeiro ]; then
    restore_fw
    trap - EXIT HUP INT TERM
    echo REBOOT_REQUIRED
else
    echo RESTORED
fi
