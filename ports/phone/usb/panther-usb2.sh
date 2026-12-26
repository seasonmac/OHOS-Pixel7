#!/system/bin/sh
# Retain the PHY vote used for initial HDC enumeration. The Exynos role
# worker needs both the glue and core to suspend between device sessions.
base=/sys/bus/platform/devices
set_policy() {
    if ! echo "$2" > "$base/$1/power/control"; then
        echo "panther-usb: failed to set $1 runtime PM to $2" > /dev/kmsg
        return 1
    fi
}
set_policy 11200000.phy on
set_policy 11210000.usb auto
set_policy 11210000.dwc3 auto
