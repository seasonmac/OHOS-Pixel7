# Pixel 7 USB 拔插与 HDC 恢复

2026-12-26，OpenHarmony 7.0.0.39，内核 6.1.162，gnss-receiver28。Mac 上 SDK 23 的 HDC 客户端和服务端均为 3.2.0c。本机记录在 out/trio2/usb31，包含设备标识，不纳入版本库。

## 已观察现象

- 14:24:03.488，Mac 的 HS01@14100000 报告 Pixel_7_HDC 物理断开。用户重新插入后手机显示充电，Mac USB 设备树没有 Pixel，HDC 保留 Offline 记录，shell 返回 E001005。重启 Mac 端 HDC 后列表为 Empty。用户在手机上关闭再打开 USB 调试后仍未枚举。
- 保持插线重启，14:43:03.857 枚举 18d1:5000，480 Mbps。14:43:05 HDC Connected，shell 成功，启动 0950fac9。Type-C 为 device，DWC3 的 b_sess 和 gadget 均为 1，UDC 绑定 11210000.dwc3，state=configured。PHY、core 和 glue 的 runtime_status 均为 active，hdcd 1194，ffs.ready=1。
- 14:45:04.275 再次拔下，主机报告 hardware connection lost。用户重新插入后未识别，第二次报告重启到桌面时仍无枚举。见 events.log、monitor.log、replug.log、start.log。单凭充电图标或 Offline 记录无法区分角色协商、USB 控制器、线材或主机端口问题。

## 复测

先用 hdc list targets -v 确认唯一指定的 panther USB 设备。向 /data/local/tmp 新建的私有目录传送 tools/power/usb_replug.sh 并核对摘要。手机在该目录先执行 `sh usb_replug.sh --once`，确认正常基线，再执行以下命令。

```sh
nohup setsid sh usb_replug.sh >events 2>err </dev/null &
```

确认 events 文件持续增长后再拔插，主机同步监测 USB 树和 HDC。脚本最多采样 180 次，每轮间隔一秒，实际间隔还包括命令执行时间。使用 up 字段核对时间，不以采样次数代替时长。恢复后取回 events 和 err，检查脚本结束再清理本次目录。禁止把重启后的值当作故障瞬间的值。

验收要求同一次启动中，断开后重新枚举，HDC Shell 和文件传输通过。若仅依靠重启恢复，仍判失败。

## 拔插现场与临时修复

再次连上后，启动为 2acc65aa。取回前一启动 0950fac9 的完整 180 次采样。usb31/phone.log 的 up=128.14 显示 online=0、session=0、otg=none。up=139.92 至 393.15 供电和 b_sess 都已恢复，USB 数据允许，OTG 仍是 none，gadget=0，UDC 绑定保持但状态为 not attached，PHY、核心和上层控制器一直 active，hdcd PID 1194、ffs.ready=1。该版 read 对没有换行的 new_data_role 返回了缺失标志，不能从 role=- 推断期望角色。

与原厂参考源码 private/google-modules/soc/gs/drivers/usb/dwc3/dwc3-exynos-otg.c 对照。角色切换前 dwc3_otg_check_usb_suspend 检查上层和核心的运行时电源状态。重新进入设备模式时，若没有其他 PHY 持有者而 pm_runtime_get_sync 返回 1，驱动会放弃本次核心初始化。旧启动脚本把两者强制保持 on，与这个条件冲突。未取得失败轮次的内核错误码，具体返回分支为源码推断。

启动 2acc65aa 保留 11200000.phy 为 on，只将 11210000.usb 和 11210000.dwc3 的 power/control 从 on 改为 auto。usb32/phone.log 显示拔线后核心和上层均为 suspended，引用计数均为 0。usb32/kernel.log 中 127.731939 秒请求 device，127.867304 秒切换完成。重连后 configured、high-speed、hdcd PID 1006 不变。Mac 14:53:04 至 14:53:12 为 Offline，14:53:13 已 Connected，Shell 和文件回传均通过，无重启。该时间段包括拔线时间。

## 构建

P0 归档输入保持不变。仓库根目录执行以下命令，从 gnss-receiver28 构建只更新 /vendor/etc/panther-usb2.sh 的试验镜像。保留文件模式、属主和原有扩展属性，检查 ext4、厂商分区文件差异和稀疏分区回读。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" LC_ALL=C; python3 -B tools/power/usb_super.py out/trio2/gnss-receiver28 ../out/jsvm01/rollback/lp.bin out/trio2/usb-auto33
(cd out/trio2/usb-auto33 && shasum -a 256 -c SHA256SUMS)
```

## 持久配置 usb-auto33

2026-12-26，候选 super.img SHA-256 为 9d01f29d7ad25df6cf88657460a17c933311423c8239f5bdcbe16746279c0f2c。候选和 gnss-receiver28 回退镜像均通过五项摘要核对。首版打包额外设置了原 inode 不存在的 SELinux 扩展属性，被差异检查拒绝，未刷写。最终版保留原有属性，481 个厂商条目只变更脚本内容。

A 槽成功位为 yes，仅刷写 super，7 段完成。启动 d5891686，USB 脚本 SHA-256 为 3a111de3c82520a8ebf45afa0b27c7134662e3ab1bc5f3ce3d70317a389355bd。未手工改写电源策略。PHY 为 on，11210000.usb 和 11210000.dwc3 均为 auto，UDC 已 configured。四个逻辑分区回读匹配，内核与 boot_a 的 Build ID 一致，桌面 EntryView 获焦，GNSS 处于待机。记录见 out/trio2/usb32/flash.log、reboot.log、pm-reboot.log、readback.log、desktop-reboot.log。

刷后物理拔插 1 次通过。14:59:37 Mac 记录 Offline，14:59:43 恢复 Connected，包含拔线时间。内核在 60.570678 秒进入 none，64.728113 秒请求 device，64.863794 秒完成，角色切换约 136 ms。启动 ID 仍为 d5891686，hdcd PID 仍为 960，HDC shell 成功，接收 /vendor/etc/panther-usb2.sh 并用 cmp 与仓库脚本逐字节比较一致。见 usb32/reboot-replug.log、kernel33.log、received.sh。两个临时目录已清理。尚未验证无插线开机后首次接入、长时间反复拔插或 OTG 主机模式。
