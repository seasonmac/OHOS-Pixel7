#!/system/bin/sh
# PUSB2: USB device-model 拓扑取证 + 强制 bind（round28）
# 逐行写 kmsg：单条记录上限约 1024B，长列表必须拆开
K=/dev/kmsg
M="$1"
e() { echo "PUSB2-$M $*" > $K; }
e "begin"

# debugfs 里的 devices_deferred 是「谁在 deferred」的权威清单
mkdir -p /data/dbg 2>/dev/null
mount debugfs debugfs /data/dbg 2>/dev/null
e "dbg-mount-ret=$?"
e "deferred-begin"
while read -r l; do e "deferred $l"; done < /data/dbg/devices_deferred 2>/dev/null
while read -r l; do e "deferred2 $l"; done < /sys/kernel/debug/devices_deferred 2>/dev/null
e "deferred-end"

for d in /sys/bus/platform/drivers/*; do e "drv ${d##*/}"; done
e "drv-end"
for d in /sys/bus/platform/devices/*; do e "dev ${d##*/}"; done
e "dev-end"

# supplier:/consumer: 符号链接直接指出 fw_devlink 在等谁
for n in 11210000.usb 11200000.phy; do
  e "top-$n-begin"
  for f in /sys/bus/platform/devices/$n/*; do
    b=${f##*/}
    if [ -L "$f" ]; then
      e "lnk $n $b -> $(readlink "$f" 2>&1)"
    else
      e "ent $n $b"
    fi
  done
  while read -r l; do e "uev $n $l"; done < /sys/bus/platform/devices/$n/uevent 2>/dev/null
  e "top-$n-end"
done

for d in /sys/class/phy/*; do e "phy ${d##*/} -> $(readlink "$d" 2>&1)"; done
e "phy-end"
while read -r n rest; do e "mod $n"; done < /proc/modules 2>/dev/null
e "mod-end"

# 强制 bind：先 PHY provider，再 glue。失败 errno 直接进 kmsg
e "bind-phy try"
echo 11200000.phy > /sys/bus/platform/drivers/phy_exynos_usbdrd/bind 2> $K
e "bind-phy-ret=$?"
sleep 1
e "bind-glue try"
echo 11210000.usb > /sys/bus/platform/drivers/exynos-dwc3/bind 2> $K
e "bind-glue-ret=$?"
sleep 1
e "udc-after=[$(ls /sys/class/udc 2>&1)]"
e "end"
