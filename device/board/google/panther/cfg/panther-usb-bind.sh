#!/system/bin/sh
# PUSB-BIND: 先补回 f1（chipset_init 会 rm b.1/f1..f11），再绑 UDC
# 同步 3 次 + 后台 40 次 x 2s；driver 真名是 exynos-dwc3（不是模块名 dwc3-exynos-usb）
K=/dev/kmsg
G=/config/usb_gadget/g1
e() { echo "PUSB-BIND $*" > $K; }
fixf1() {
  rm $G/configs/b.1/f1 2>/dev/null
  ln -s $G/functions/ffs.hdc $G/configs/b.1/f1 2> $K
  e "f1 ret=$? now=[$(readlink $G/configs/b.1/f1 2>&1)]"
}
e "begin"
fixf1
i=0
while [ $i -lt 3 ]; do
  i=$((i+1))
  U=$(ls /sys/class/udc 2>/dev/null | head -1)
  e "sync$i udc=[$U]"
  if [ -n "$U" ]; then
    fixf1
    echo "$U" > $G/UDC 2> $K
    e "sync$i ret=$? now=[$(cat $G/UDC 2>&1)]"
  fi
  sleep 1
done
(
  j=0
  while [ $j -lt 40 ]; do
    j=$((j+1))
    U=$(ls /sys/class/udc 2>/dev/null | head -1)
    e "bg$j udc=[$U] cur=[$(cat $G/UDC 2>&1)]"
    if [ -n "$U" ]; then
      fixf1
      echo "$U" > $G/UDC 2> $K
      e "bg$j ret=$? now=[$(cat $G/UDC 2>&1)]"
    fi
    if [ $((j % 10)) -eq 1 ]; then
      e "bg$j exydrv=[$(ls /sys/bus/platform/drivers/exynos-dwc3 2>&1)]"
      e "bg$j phydrv=[$(ls /sys/bus/platform/drivers/phy_exynos_usbdrd 2>&1)]"
    fi
    sleep 2
  done
  e "bg-end j=$j"
) > $K 2>&1 &
e "end"
