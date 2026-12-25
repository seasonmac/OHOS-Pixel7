#!/system/bin/sh
# Read-only. Never open any character device or inspect enrolled data.
set -eu
printf 'kernel=%s\n' "$(uname -r)"
for p in /vendor/modules/fps_touch_handler.ko /sys/module/fps_touch_handler \
    /sys/bus/platform/devices/odm:fps_touch_handler/driver \
    /dev/fth_fd /dev/goodix_fp /dev/dma_heap/system /dev/trusty-ipc-dev0 \
    /sys/module/trusty_core/parameters/use_high_wq \
    /sys/module/trusty_virtio/parameters/use_high_wq \
    /sys/class/backlight/panel0-backlight/local_hbm_mode \
    /vendor/bin/storageproxyd /vendor/bin/trusty_apploader /vendor/firmware/g7.app \
    /vendor/lib64/libtrusty.so /vendor/lib64/libgf_hal.so /vendor/lib64/fp_utils.so \
    /vendor/bin/hw/android.hardware.biometrics.fingerprint-service.goodix
do
    if [ -e "$p" ]; then echo "present $p"; else echo "unseen $p"; fi
done
node=/sys/bus/platform/devices/odm:fps_touch_handler/of_node
for key in status compatible; do
    if [ -r "$node/$key" ]; then
        case "$key" in
            status) expected=okay ;;
            compatible) expected=google,fps-touch-handler ;;
        esac
        if grep -qF "$expected" "$node/$key"; then
            echo "dt.$key=$expected"
        else
            echo "dt.$key=unknown"
        fi
    fi
done
# Mirror fth_touch_ids and fth_touch_connect. Print no unique identifiers.
matches=0
bound=0
devices=0
while IFS= read -r line; do
    case "$line" in
        I:*) devices=$((devices + 1)); google=0; handler=0 ;;
        "U: Uniq=google_touchscreen"*) google=1 ;;
        "H: Handlers="*fth_touch*) handler=1 ;;
        "B: EV="*)
            if [ "$google" = 1 ]; then
                ev=${line#*=}
                case "$ev" in
                    *[!0-9a-fA-F]*|'') echo 'invalid EV bitmap' >&2; exit 1 ;;
                esac
                if [ $((0x$ev & 8)) != 0 ]; then
                    matches=$((matches + 1))
                    bound=$((bound + handler))
                fi
            fi ;;
    esac
done < /proc/bus/input/devices
[ "$devices" -gt 0 ] || exit 1
printf 'fth_eligible=%s\nfth_bound=%s\n' "$matches" "$bound"
