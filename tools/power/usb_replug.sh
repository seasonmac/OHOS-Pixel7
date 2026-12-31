#!/system/bin/sh
# On-device recorder. Run detached before unplugging. Only stdout is written.
# Keep the file in /data/local/tmp so a reboot does not erase the last samples.
set -u
umask 077
case "${1:-}" in
    --once) samples=1 ;;
    '') samples=180 ;;
    *) exit 2 ;;
esac
read -r hardware extra <<EOF
$(param get ohos.boot.hardware)
EOF
[ "$hardware" = panther ] && [ -z "$extra" ] || exit 3
read_one() {
    val=-
    if [ -r "$1" ]; then
        IFS= read -r val < "$1" || :
    fi
    printf '%s' "${val:--}"
}
base=/sys/bus/platform/devices
glue=$base/11210000.usb
udc=/sys/class/udc/11210000.dwc3
usb=/sys/class/power_supply/usb
bat=/sys/class/power_supply/battery
printf 'boot=%s\n' "$(read_one /proc/sys/kernel/random/boot_id)"
i=0
while [ "$i" -lt "$samples" ]; do
    read -r up rest < /proc/uptime || exit 1
    printf 'up=%s online=%s present=%s data=%s role=%s enabled=%s session=%s otg=%s gadget=%s udc=%s state=%s speed=%s phy=%s core=%s glue=%s core_refs=%s glue_refs=%s hdcd=%s ffs=%s config=%s usb_state=%s battery=%s counter_uah=%s current_ua=%s\n' \
        "$up" "$(read_one "$usb/online")" "$(read_one "$usb/present")" \
        "$(read_one /sys/class/typec/port0/data_role)" "$(read_one "$glue/new_data_role")" \
        "$(read_one "$glue/usb_data_enabled")" "$(read_one "$glue/dwc3_exynos_otg_b_sess")" \
        "$(read_one "$glue/dwc3_exynos_otg_state")" "$(read_one "$glue/dwc3_exynos_gadget_state")" \
        "$(read_one /config/usb_gadget/g1/UDC)" "$(read_one "$udc/state")" \
        "$(read_one "$udc/current_speed")" "$(read_one "$base/11200000.phy/power/runtime_status")" \
        "$(read_one "$base/11210000.dwc3/power/runtime_status")" \
        "$(read_one "$base/11210000.usb/power/runtime_status")" \
        "$(read_one "$base/11210000.dwc3/power/runtime_usage")" "$(read_one "$glue/power/runtime_usage")" \
        "$(pidof hdcd || echo -)" "$(param get sys.usb.ffs.ready)" \
        "$(param get sys.usb.config)" "$(param get sys.usb.state)" \
        "$(read_one "$bat/capacity")" "$(read_one "$bat/charge_counter")" "$(read_one "$bat/current_now")"
    i=$((i+1))
    if [ "$i" -lt "$samples" ]; then sleep 1; fi
done
