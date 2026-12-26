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
