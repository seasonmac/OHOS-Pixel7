#!/system/bin/sh
K=/dev/kmsg
M="$1"
echo "PUSB-$M begin" > $K
echo "PUSB-$M udcls=[$(ls -l /sys/class/udc 2>&1)]" > $K
echo "PUSB-$M udcnames=[$(ls /sys/class/udc 2>&1)]" > $K
echo "PUSB-$M dwc3drv=[$(ls /sys/bus/platform/drivers/dwc3 2>&1)]" > $K
echo "PUSB-$M exydrv=[$(ls /sys/bus/platform/drivers/dwc3-exynos-usb 2>&1)]" > $K
echo "PUSB-$M phydrv=[$(ls /sys/bus/platform/drivers/phy-exynos-usbdrd 2>&1)]" > $K
echo "PUSB-$M g1udc=[$(cat /config/usb_gadget/g1/UDC 2>&1)]" > $K
echo "PUSB-$M funcs=[$(ls /config/usb_gadget/g1/functions 2>&1)]" > $K
echo "PUSB-$M b1=[$(ls -l /config/usb_gadget/g1/configs/b.1 2>&1)]" > $K
echo "PUSB-$M ffs=[$(ls -l /dev/usb-ffs/hdc 2>&1)]" > $K
echo "PUSB-$M role=[$(cat /sys/class/usb_role/*/role 2>&1)]" > $K
echo "PUSB-$M usbdev=[$(ls -d /sys/bus/platform/devices/*usb* 2>&1)]" > $K
echo "PUSB-$M end" > $K
