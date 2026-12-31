#!/system/bin/sh
# PUSB3 (round42) —— 第 17 环已重新定界：UDC 已注册、gadget 软件侧绑定成功(ret=0)、
#   但 round41 主机侧 157 次采样证明 OHOS 全程设备从未上 USB 总线。
#   klog40: pipe3_init@0.795 -> power_off x2@13.575(与 switch_root 同时) -> 再无 pipe3_init。
#   首要嫌疑 = runtime PM 把 PHY/dwc3 挂起后未唤醒 ⇒ 无 D+ 上拉。
# ★ 存活预算：v2 实测只输出 9 条 kmsg(0.136s) 就在 15.088s 静默。
#   故本版「动作先做、日志后置」，前 8 条内完成全部关键动作与读数。
K=/dev/kmsg
P=/sys/bus/platform/devices
D=$P/11210000.dwc3
U=$P/11210000.usb
Y=$P/11200000.phy
C=/sys/class/udc/11210000.dwc3
G=/config/usb_gadget/g1
e() { echo "PUSB3 $*" > $K; }
echo on > /proc/sys/kernel/printk_devkmsg 2>/dev/null

# --- 动作 1：禁止 autosuspend（纯写，无子 shell，最快）---
echo on > $Y/power/control 2>/dev/null; A=$?
echo on > $D/power/control 2>/dev/null; B=$?
echo on > $U/power/control 2>/dev/null; E=$?
e "begin pm-ctl-on phy=$A core=$B glue=$E"

# --- 动作 2：立刻读回状态（3 条内拿全判据）---
e "rt phy=[$(cat $Y/power/runtime_status 2>&1)] core=[$(cat $D/power/runtime_status 2>&1)] glue=[$(cat $U/power/runtime_status 2>&1)]"
e "udc=[$(ls /sys/class/udc 2>&1)] state=[$(cat $C/state 2>&1)] speed=[$(cat $C/current_speed 2>&1)]"
e "g1 UDC=[$(cat $G/UDC 2>&1)] func=[$(cat $C/function 2>&1)]"
e "ctl phy=[$(cat $Y/power/control 2>&1)] core=[$(cat $D/power/control 2>&1)]"

# --- 动作 3：后台采样环（独立 pid，争取活过 15.1s 静默窗）---
(
  j=0
  while [ $j -lt 20 ]; do
    j=$((j+1))
    echo "PUSB3BG j=$j st=[$(cat $C/state 2>&1)] rt=[$(cat $Y/power/runtime_status 2>&1)] udc=[$(cat $G/UDC 2>&1)]" > $K
    sleep 3
  done
  echo "PUSB3BG end" > $K
) &

e "end"
                                                                                                                                                                                                                                                                                             